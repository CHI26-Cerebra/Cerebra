import json
import sqlite3
import traceback
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional, Union, Tuple, Literal
from typeguard import typechecked
from multiprocessing import Process, Queue

from Auxiliary import dataType as dt
from Auxiliary import constant as const
from Auxiliary import utils
from debugger import debugger

def _worker(queue: Queue, db_path: str, sql: str) -> None:
	conn = None
	try:
		# Create new connection in subprocess
		conn = sqlite3.connect(db_path)
		cursor = conn.cursor()
		cursor.execute(sql)
		result = cursor.fetchall()
		description = list(cursor.description)
		conn.close()
		queue.put(('success', result, description))
	except Exception as e:
		if conn:
			conn.close()
		queue.put(('error', str(e), None))

@typechecked
def openDescriptionFile(filepath: str, ddl: Dict[str, Dict[str, Any]]) -> str:
    res: str = ""
    if not filepath.endswith('.csv'):
        raise ValueError("File must be a CSV file.")
    try:
        df = pd.read_csv(filepath, encoding='utf-8')
        for idx, row in df.iterrows():
            if row['original_column_name'] not in ddl:
                raise ValueError(f"Column {row['original_column_name']} not found in the DDL. DDL has {list(ddl.keys())}.")
            
            coldef = ddl[row['original_column_name']]
            pk_str = 'primary key, ' if coldef['primary_key'] else ''
            notnull_str = 'not null, ' if coldef['not_null'] and not coldef["primary_key"] else ''
            dflt_str = f'default value: {coldef["default_value"]}, ' if coldef['default_value'] is not None else ''

            res += f"{row['original_column_name']} ({pk_str}{notnull_str}type: {coldef['type']}, {dflt_str}description: {row['column_description']})\n"

            if pd.isna(row['value_description']):
                continue
            res += f"  - Value description:\n"
            vdes = str(row['value_description']).split('\n')
            for v in vdes:
                res += f"    - {v.strip()}\n"
    except Exception as e:
        raise RuntimeError(f"Failed to read the file {filepath}: {e}")
    return res.strip()

@typechecked
class DBApi:
	def __init__(self) -> None:
		# db_path is the path with .sqlite suffix
		self.db_path: Optional[str] = None

		# Cache
		self.db_all_description_cache: Optional[List[dt.TableDescrip]] = None
		self.data_sample_cache: Optional[List[dt.TableSampleValue]] = None

	@property
	def schema_path(self) -> Optional[str]:
		if not self.db_path or not Path(self.db_path).exists():
			return None
		return str(Path(self.db_path).parent / "database_description")
	
	@property
	def debug_folder_path(self) -> Optional[str]:
		if not self.db_path or not Path(self.db_path).exists():
			return None
		return str(Path(self.db_path).parent / "debug")
	
	@property
	def know_folder_path(self) -> Optional[str]:
		if not self.db_path or not Path(self.db_path).exists():
			return None
		return str(Path(self.db_path).parent / "knowledge")

	def checkDBPath(self) -> None:
		if not self.db_path:
			raise ValueError("[DBApi.checkDBPath] Database path is not set.")
		if not Path(self.db_path).exists():
			raise ValueError(f"[DBApi.checkDBPath] Database path {self.db_path} does not exist.")

	def setDBPath(self, db_path: Optional[str]) -> None:
		# Clear cache first
		if self.db_path != db_path:
			self.db_all_description_cache = None
			self.data_sample_cache = None

		# Set db_path
		self.db_path = db_path
		if self.db_path:
			if not Path(self.schema_path).exists():
				raise ValueError(f"[DBApi.setDBPath] Schema path {self.schema_path} does not exist.")

	def getAllTableSQLStr(self) -> str:
		return "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
	
	def getAllColumnsSQLStr(self, table_name: str) -> str:
		return f"PRAGMA table_info({table_name});"
	
	def getTableNumRowsSQLStr(self, table_name: str) -> str:
		return f"""SELECT COUNT(*) as num_rows FROM {table_name};"""
	
	def getTableSampleValueSQLStr(self, table_name: str, num_samples: int) -> str:
		return f"SELECT * FROM {table_name} LIMIT {num_samples};"

	def getOriginSchema(self, num_unique_val: int = 5) -> Dict[str, dt.TableLvProfile]:
		is_success, tables, _description = self.executeSql(self.getAllTableSQLStr())
		origin_schema = {}
		for table in tables:
			table_name = table[0]
			is_success, columns, _description = self.executeSql(self.getAllColumnsSQLStr(table_name))
			column_profiles = []
			for col in columns:
				cid, name, col_type, notnull, dflt_value, pk = col
				unique_values: Optional[List[Optional[str]]] = None
				min_val: Union[None, int, float] = None
				max_val: Union[None, int, float] = None
				# Query to get unique values for the column
				if col_type == "TEXT":
					is_success, unique_vals, _description = self.executeSql(f"SELECT DISTINCT {name} FROM {table_name} LIMIT {num_unique_val};")
					unique_values = [val[0] for val in unique_vals] if unique_vals else None
				elif col_type in ["INTEGER", "REAL"]:
					is_success, min_max, _description = self.executeSql(f"SELECT MIN({name}), MAX({name}) FROM {table_name};")
					min_val, max_val = min_max[0]
				elif col_type in ["NULL", "DATE"]:
					pass
				else:
					debugger.warning(f"[getOriginSchema] Unsupported column type {col_type} for column {name} in table {table_name}. Skipping unique values and min/max calculations.")
				column_profile = dt.ColumnLvProfile(
					column_name=name,
					data_type=col_type,
					is_primary_key=bool(pk),
					is_nullable=bool(notnull),
					unique_values=unique_values,
					min_value=min_val,
					max_value=max_val
				)
				column_profiles.append(column_profile)
			origin_schema[table_name] = dt.TableLvProfile(
				table_name=table_name,
				column_profiles=column_profiles
			)
		
		return origin_schema

	def getColNamesFromOriginSchema(self, schema_from_db: Dict[str, dt.TableLvProfile]) -> List[str]:
		col_names: List[str] = []
		for table in schema_from_db.values():
			for col in table["column_profiles"]:
				col_names.append(col["column_name"])
		return col_names
	
	def cmpSQLRes(self, sql1: str, sql2: str, first_n: int = 5) -> Tuple[bool, List[List[Any]], List[List[Any]]]:
		try:
			success1, res1, _description1 = self.executeSqlWithTimeout(sql1, const.DB_API_TIMEOUT)
			if not success1:
				raise sqlite3.Error(res1[0])

			success2, res2, _description2 = self.executeSqlWithTimeout(sql2, const.DB_API_TIMEOUT)
			if not success2:
				raise sqlite3.Error(res2[0])

			res1_first_n_tuple = res1[:first_n]
			res2_first_n_tuple = res2[:first_n]
			res1_first_n = [[val for val in row] for row in res1_first_n_tuple]
			res2_first_n = [[val for val in row] for row in res2_first_n_tuple]

			if len(res1) != len(res2):
				return False, res1_first_n, res2_first_n
			for row1, row2 in zip(res1, res2):
				if len(row1) != len(row2):
					return False, res1_first_n, res2_first_n
				for val1, val2 in zip(row1, row2):
					if val1 != val2:
						return False, res1_first_n, res2_first_n
			return True, [], []
		except sqlite3.Error as e:
			debugger.error(f"SQL execution error: {e}")
			return False, [], []

	def executeSql(self, sql: str) -> Tuple[bool, List[Any], List[tuple]]:
		"""The fast version of executeSqlWithTimeout. Do not include process switching time."""
		self.checkDBPath()
		is_success: bool = True
		result: List[Any] = []
		description: List[tuple] = []
		conn = None
		try:
			conn = sqlite3.connect(self.db_path)
			cursor = conn.cursor()
			cursor.execute(sql)
			result = cursor.fetchall()
			description = list(cursor.description)
			conn.close()
			is_success = True
		except Exception as e:
			is_success = False
			if conn:
				conn.close()
			result = [f"SQL execution error: {str(e)}\n{traceback.format_exc()}"]
			description = []
		return is_success, result, description

	def executeMultiSql(self, sql_no_res: List[str], sql_with_res: List[str]) -> Tuple[bool, List[Tuple[List[Any], List[tuple]]]]:
		"""Multiple queries must be submitted in one connection. E.g. temp tables"""
		self.checkDBPath()
		is_success: bool = True
		collection: List[Tuple[List[Any], List[tuple]]] = []
		conn = None
		try:
			conn = sqlite3.connect(self.db_path)
			cursor = conn.cursor()
			for sql in sql_no_res:
				cursor.execute(sql)
			for sql in sql_with_res:
				result: List[Any] = []
				description: List[tuple] = []
				cursor.execute(sql)
				result = cursor.fetchall()
				description = list(cursor.description)
				collection.append((result, description))
			conn.close()
			is_success = True
		except Exception as e:
			is_success = False
			if conn:
				conn.close()
			collection = [([f"SQL execution error: {str(e)}\n{traceback.format_exc()}"], [])]
		return is_success, collection

	def executeSqlWithTimeout(self, sql: str, timeout: int) -> Tuple[bool, List[Any], List[tuple]]:
		self.checkDBPath()
		queue = Queue()
		# Pass database path instead of connection object to avoid pickling issues
		process = Process(target=_worker, args=(queue, self.db_path, sql))
		process.start()
		process.join(timeout)

		if process.is_alive():
			process.terminate()
			process.join()
			return False, [f"SQL execution timed out after {timeout} seconds: {sql}"], []
		if queue.empty():
			return False, [f"Process terminated without result: {sql}"], []

		status, result, description = queue.get()
		if status == 'error':
			return False, ["Error in _worker: " + result], []
		return True, result, description

	def readAllDatabaseDescrip(self) -> Dict[str, List[dt.ColumnDescrip]]:
		self.checkDBPath()
		all_descrip: Dict[str, List[dt.ColumnDescrip]] = {}
		sp = Path(self.schema_path)
		for file in sp.glob("*.csv"):
			if not file.is_file():
				continue
			table_name = file.stem
			d = self.readDatabaseDescrip(table_name, self.schema_path)
			all_descrip[table_name] = d[table_name]
		return all_descrip

	def readDatabaseDescrip(self, table_name: str, schema_path: str) -> Dict[str, List[dt.ColumnDescrip]]:
		file_path = Path(schema_path) / f"{table_name}.csv"
		if not file_path.exists():
			raise ValueError(f"[DBApi.readDatabaseDescrip] Error: {file_path} does not exist.")
		df = pd.read_csv(file_path, encoding='utf-8')
		df = df[["original_column_name", "column_description", "value_description"]]
		df = df.rename(columns={"original_column_name": "column_name"})  # Align with extractNLKnow.py
		
		# to_json will convert NaN to null
		table_dict = json.loads(df.to_json(orient='records', index=False))
		new_table_dict: List[dt.ColumnDescrip] = []
		for col in table_dict:
			new_col: dt.ColumnDescrip = dt.ColumnDescrip(
				column_name=col["column_name"],
				column_description=col["column_description"] if col["column_description"] is not None else "",
				value_description=col.get("value_description"),
			)
			new_table_dict.append(new_col)
		data_dict: Dict[str, List[dt.ColumnDescrip]] = {
			table_name: new_table_dict
		}
		return data_dict

	def saveDatabaseDescrip(self, data_dict: Dict[str, List[dt.ColumnDescrip]]) -> None:
		Path(self.schema_path).mkdir(parents=True, exist_ok=True)
		for table_name, columns in data_dict.items():
			df = pd.DataFrame(columns)
			df = df.rename(columns={"column_name": "original_column_name"}) # Align with extractNLKnow.py
			df.to_csv(Path(self.schema_path) / f"{table_name}.csv", index=False)

	def getDDL(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
		conn = sqlite3.connect(self.db_path)
		cursor = conn.cursor()
		cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
		tables = cursor.fetchall()
		tables_names = [table[0] for table in tables]
		# Get column names and types for each table
		ddl_statements: Dict[str, Dict[str, Dict[str, Any]]] = {}
		for table in tables_names:
			cursor.execute(f"PRAGMA table_info({table});")
			columns = cursor.fetchall()
			# Build CREATE TABLE statement
			column_definitions: Dict[str, Dict[str, Any]] = {}
			for col in columns:
				cid, name, col_type, notnull, dflt_value, pk = col
				col_def: Dict[str, Any] = {
					"name": name,
					"type": col_type,
					"primary_key": not not pk,
					"not_null": not not notnull,
					"default_value": dflt_value,
				}
				column_definitions[name] = col_def
			ddl_statements[table] = column_definitions
		cursor.close()
		conn.close()
		return ddl_statements
	
	def getAllDescriptions(self) -> List[dt.TableDescrip]:
		self.checkDBPath()
		if not Path(self.schema_path).is_dir():
			raise ValueError("Provided path is not a directory.")

		# Apply cache first
		if self.db_all_description_cache is not None:
			return self.db_all_description_cache

		descriptions: List[dt.TableDescrip] = []
		ddls = self.getDDL()

		# for filename in os.listdir(descrip_folder):
		for filename in Path(self.schema_path).iterdir():
			if filename.suffix == '.csv':
				try:
					tab_name = filename.stem # Remove '.csv' from filename
					if tab_name not in ddls:
						raise ValueError(f"Table {tab_name} not found in the database DDL. DDL has {list(ddls.keys())}.")
					description = openDescriptionFile(str(filename), ddls[tab_name])
					descriptions.append({
						"tablename": tab_name,
						"description": description
					})
				except Exception as e:
					debugger.error(f"Error processing file {filename}: {e}")
		
		# Update cache
		self.db_all_description_cache = descriptions
		return descriptions

	def getTableSampleValue(self, num_samples: int) -> List[dt.TableSampleValue]:
		self.checkDBPath()

		# Apply cache first
		if self.data_sample_cache is not None:
			return self.data_sample_cache

		is_success, tables, _description = self.executeSql(self.getAllTableSQLStr())
		res: List[dt.TableSampleValue] = []
		for table in tables:
			table_name = table[0]
			# num_rows
			is_success, _num_rows, _description = self.executeSql(self.getTableNumRowsSQLStr(table_name))
			if not is_success:
				raise ValueError(f"[getTableSampleValue] Failed to get number of rows for table {table_name}: {_num_rows[0]}")
			num_rows = _num_rows[0][0]

			# columns and samples
			is_success, sample_values, headers_info = self.executeSql(self.getTableSampleValueSQLStr(table_name, num_samples))
			if not is_success:
				raise ValueError(f"[getTableSampleValue] Failed to get sample values for table {table_name}: {sample_values[0]}")

			columns: List[str] = [header[0] for header in headers_info]
			samples: List[List[Any]] = [list(row) for row in sample_values]

			# column types
			is_success, column_meta, _description = self.executeSql(self.getAllColumnsSQLStr(table_name))
			if not is_success:
				raise ValueError(f"[getTableSampleValue] Failed to get column metadata for table {table_name}: {column_meta[0]}")
			column_types: List[Literal["categorical", "numerical", "unknown"]] = []  # Assuming the second element is the type
			for i, cm in enumerate(column_meta):
				cm_name = cm[1]
				cm_type = cm[2]
				if i >= len(columns) or cm_name != columns[i]:
					raise ValueError(f"""{str(i)} >= {str(len(columns))} OR Column name mismatch: {cm_name} != {columns[i]} in table {table_name}""")
				if cm_type in ["TEXT", "NULL"]:
					column_types.append("categorical")
				elif cm_type in ["INTEGER", "REAL", "DATE"]:
					column_types.append("numerical")
				else:
					column_types.append("unknown")

			res.append(dt.TableSampleValue(
				table_name=table_name,
				num_rows=num_rows,
				column_types=column_types,
				columns=columns,
				samples=samples
			))

		# Update cache
		self.data_sample_cache = res
		return res
	
	def getColumnTypes4Query(self, subquery_sql: str) -> List[Tuple[str, str]]:
		self.checkDBPath()
		conn = sqlite3.connect(self.db_path)
		cursor = conn.cursor()
    
		# Create temporary table to store subquery results
		temp_table_name = "__temp_column_types__"
		cursor.execute(f"DROP TABLE IF EXISTS {temp_table_name}")
		cursor.execute(f"CREATE TEMPORARY TABLE {temp_table_name} AS {subquery_sql}")
		
		# Get column names from the temporary table
		cursor.execute(f"SELECT * FROM {temp_table_name} LIMIT 1")
		columns: List[str] = [desc[0] for desc in list(cursor.description)]
		if not columns:
			conn.close()
			return []
		
		# Construct typeof SQL statement to query from the temporary table
		debugger.info(f"column: {columns}")
		type_sql = "SELECT " + ", ".join([f"typeof(\"{col}\")" for col in columns]) + f" FROM {temp_table_name} LIMIT 1"
		cursor.execute(type_sql)
		types_row = cursor.fetchone()

		# If there's no data, the type might be undetermined
		if types_row is None:
			types_row = ['unknown'] * len(columns)
		conn.close()
		return list(zip(columns, types_row))

	def calIntermediateResult(self, query_type: dt.InterQueryTypeT, debug_sql: List[str]) -> dt.IntermediateQueryRes:
		inter_res: Optional[dt.IntermediateQueryRes] = None

		if query_type == "calculation":
			if len(debug_sql) != 1:
				raise ValueError(f"[calIntermediateResult] Invalid debug_sql length for calculation query: {len(debug_sql)}. The debug_sql is:\n{debug_sql}")
			is_success, result, description = self.executeSql(debug_sql[0])
			if not is_success:
				raise ValueError(f"[calIntermediateResult] Failed to execute calculation debug SQL:\n{result[0]}")
			inter_cal = dt.InterCalRes(
				dst_table_samp = [list(r) for r in result],
				dst_table_col = utils.descrip2List(description)
			)
			inter_res = dt.IntermediateQueryRes(
				query_type = query_type,
				calculation_res = inter_cal,
				condition_res = None,
				relation_res = None,
				dimension_res = None,
				output_res = None,
				subquery_res = None
			)
		elif query_type == "condition":
			if len(debug_sql) not in [3, 4]:
				raise ValueError(f"[calIntermediateResult] Invalid debug_sql length for condition query: {len(debug_sql)}. The debug_sql is:\n{debug_sql}")
			is_success, collection = self.executeMultiSql([], debug_sql)
			if not is_success:
				raise ValueError(f"[calIntermediateResult] Failed to execute condition debug SQLs:\n{collection[0][0][0]}")
			samp_result, samp_cols = collection[0]
			# Take the second sql [1], take the "result" [0], access the first row [0], first column [0] 
			num_row_no_cond: int = collection[1][0][0][0]
			num_row_one_cond: int = collection[2][0][0][0]
			num_row_all_cond: int = collection[3][0][0][0] if len(collection) == 4 else num_row_one_cond
			inter_cond = dt.InterConRes(
				dst_table_samp = [list(r) for r in samp_result],
				dst_table_col = utils.descrip2List(samp_cols),
				num_rows_no_cond = num_row_no_cond,
				num_rows_one_cond = num_row_one_cond,
				num_rows_all_cond = num_row_all_cond
			)
			inter_res = dt.IntermediateQueryRes(
				query_type = query_type,
				calculation_res = None,
				condition_res = inter_cond,
				relation_res = None,
				dimension_res = None,
				output_res = None,
				subquery_res = None
			)
		elif query_type == "relation":
			if len(debug_sql) != 2:
				raise ValueError(f"[calIntermediateResult] Invalid debug_sql length for relation query: {len(debug_sql)}. The debug_sql is:\n{debug_sql}")
			is_success, collection = self.executeMultiSql([], debug_sql)
			if not is_success:
				raise ValueError(f"[calIntermediateResult] Failed to execute relation debug SQLs:\n{collection[0][0][0]}")
			samp_result, samp_cols = collection[0]
			result, description = collection[1]
			row_num: int = result[0][0]
			inter_rel = dt.InterRelRes(
				dst_table_samp = [list(r) for r in samp_result],
				dst_table_col = utils.descrip2List(samp_cols),
				num_rows = row_num
			)
			inter_res = dt.IntermediateQueryRes(
				query_type = query_type,
				calculation_res = None,
				condition_res = None,
				relation_res = inter_rel,
				dimension_res = None,
				output_res = None,
				subquery_res = None
			)
		elif query_type == "dimension":
			if len(debug_sql) != 1:
				raise ValueError(f"[calIntermediateResult] Invalid debug_sql length for dimension query: {len(debug_sql)}. The debug_sql is:\n{debug_sql}")
			is_success, result, description = self.executeSql(debug_sql[0])
			if not is_success:
				raise ValueError(f"[calIntermediateResult] Failed to execute dimension debug SQL:\n{result[0]}")
			inter_dim = dt.InterDimRes(
				dst_table_samp = [list(r) for r in result],
				dst_table_col = utils.descrip2List(description)
			)
			inter_res = dt.IntermediateQueryRes(
				query_type = query_type,
				calculation_res = None,
				condition_res = None,
				relation_res = None,
				dimension_res = inter_dim,
				output_res = None,
				subquery_res = None
			)
		elif query_type == "output":
			if len(debug_sql) != 8:
				raise ValueError(f"[calIntermediateResult] Invalid debug_sql length for output query: {len(debug_sql)}. The debug_sql is:\n{debug_sql}")
			is_success, collection = self.executeMultiSql(debug_sql[0:4], debug_sql[4:])
			if not is_success:
				raise ValueError(f"[calIntermediateResult] Failed to execute output debug SQLs:\n{collection[0][0][0]}")
			samp_result, samp_cols = collection[0]
			samp_result_wo, samp_cols_wo = collection[1]
			num_row: int = collection[2][0][0][0]
			num_row_wo: int = collection[3][0][0][0]
			inter_out = dt.InterOutRes(
				dst_table_samp = [list(r) for r in samp_result],
				dst_table_col = utils.descrip2List(samp_cols),
				dst_table_samp_wo = [list(r) for r in samp_result_wo],
				dst_table_col_wo = utils.descrip2List(samp_cols_wo),
				num_rows = num_row,
				num_rows_wo = num_row_wo
			)
			inter_res = dt.IntermediateQueryRes(
				query_type = query_type,
				calculation_res = None,
				condition_res = None,
				relation_res = None,
				dimension_res = None,
				output_res = inter_out,
				subquery_res = None
			)
		else:
			# For Subquery, debug_sql[0] is the subquery, while debug_sql[1] is the whole query
			if len(debug_sql) != 2:
				raise ValueError(f"[calIntermediateResult] Invalid debug_sql length for subquery query: {len(debug_sql)}. The debug_sql is:\n{debug_sql}")

			sc_sql: str = utils.getSCSQLFromStrs(debug_sql[0], debug_sql[1])
			is_success, result, description = self.executeSql(sc_sql)
			if not is_success:
				raise ValueError(f"[calIntermediateResult] Failed to execute subquery debug SQL:\n{result[0]}\n\nThe self-contained SQL is:\n{utils.formatSQLStr(sc_sql)}")
			col_types: List[Tuple[str, str]] = self.getColumnTypes4Query(sc_sql)
			debugger.info(f"Subquery column types: {col_types}")
			inter_sub = dt.InterSubRes(
				dst_table_samp = [list(r) for r in result],
				dst_table_col = utils.descrip2List(description),
				dst_table_col_type = [const.DATA_TYPE_MAP.get(ct[1].upper(), "unknown") for ct in col_types]
			)

			inter_res = dt.IntermediateQueryRes(
				query_type = query_type,
				calculation_res = None,
				condition_res = None,
				relation_res = None,
				dimension_res = None,
				output_res = None,
				subquery_res = inter_sub
			)

		return inter_res