import os
import copy
import json
import time
import traceback
from pathlib import Path
from flask import request, Flask
from flask.json import jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from typeguard import typechecked
from typing import Optional, Tuple, List, Dict, Any, Literal, Set
from sqlglot import exp

from dbApi import DBApi
from CodeManager.scriptManager import ScriptManager
import CodeManager.knowMerge as km
import CodeManager.flowChart as fc
from Prompts.retriever import CodeRetriever
from Prompts.client import LLMClient
from debugger import debugger, initDebugFile
import Auxiliary.constant as const
import Auxiliary.dataType as dt
import Auxiliary.utils as utils

# Global variables and configs
load_dotenv()
app = Flask(__name__)
CORS(app)
db_api = DBApi()
manager = ScriptManager()
client = LLMClient(const.API_TYPE)
code_retr: Optional[CodeRetriever] = None


@typechecked
def processFakeRes(file_path: str) -> dict:
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    sql_script = data['sql_script']
    fake_anno: List[dt.SQLAnnotation] = []    
    for annotation in data['annotations']:
        sql_substring = annotation['sql_substring']
        _positions = fc.findSQLSubstringPositions(sql_script, sql_substring)
        concept = annotation['concept']

        positions: Optional[dt.AnnoPosition] = None
        if _positions:
            positions = dt.AnnoPosition(
                start = _positions[0],
                end = _positions[1]
            )
        else:
            positions = None
            debugger.error(f"[processFakeRes] No match found for: {sql_substring[:50]}...")

        fake_anno.append(dt.SQLAnnotation(
            sql_substring = sql_substring,
            debug_sql = [], # This is the old version of the debugging constant. So it does not support debug_sql.
            clause = "select_exps", # It does not support
            subquery_name = const.MAIN_QUERY, # It does not support
            subquery_sql = "", # It does not support
            positions = positions,
            concept = dt.LiteConcept(
                name = concept["name"],
                type = concept["type"],
                description = concept["description"],
                is_reuse = concept["is_reuse"]
            ),
            intermediate_result = None,
            limit_rows=None
        ))
    return {
        "sql_script": sql_script,
        "annotations": fake_anno
    }

@typechecked
def _get_new_subquery_name(state: dict) -> str:
    """Generate a unique anonymous subquery name from shared state."""
    state['subquery_counter'] += 1
    return f"subquery_{state['subquery_counter']}"

@typechecked
def generate_sql_flow_chart(response_data: dict, dialect: str = "sqlite") -> dict:
    """
    Split SQL script into subquery nodes and edges for flowchart structure.

    Args:
        response_data (dict): Input dictionary containing "sql_script".
        dialect (str): SQL dialect for parsing.

    Returns:
        dict: Flowchart dictionary containing "nodes" and "edges".
    """
    sql_script = response_data["sql_script"]

    # Initialize state
    nodes = {}
    edges = []
    state = {
        'subquery_counter': 0,
        'visited_expressions': set()
    }

    # 1. Parse SQL
    ast = utils.sqlStr2Tree(sql_script, dialect=dialect)

    # 2. Recursively traverse AST to build graph
    _traverse_ast_simple(ast, const.MAIN_QUERY, None, nodes, edges, state, dialect)

    # 3. Fix CTE connection relationships
    edges = _fix_cte_connections_simple(nodes, edges, ast)

    # Convert dictionary to list to maintain insertion order
    nodes_list = list(nodes.values())

    return {
        "nodes": nodes_list,
        "edges": edges
    }

@typechecked
def _traverse_ast_simple(expression: exp.Expression, name: str, parent_name: Optional[str], 
                         nodes: dict, edges: list, state: dict, dialect: str) -> None:
    """
    Simplified recursive traversal function, focusing only on SQL structure, not handling annotations and concepts

    Args:
        expression: Current sqlglot expression node being visited
        name: Name of the current expression node
        parent_name: Name of the parent node
        nodes: Dictionary to store all node information (mutable)
        edges: List to store all edge information (mutable)
        state: Shared state dictionary containing counter and visited set (mutable)
        dialect: SQL dialect
    """
    if id(expression) in state['visited_expressions']:
        if parent_name:
            edges.append({
                "from": name,
                "to": parent_name,
                "type": "arrow"
            })
        return

    state['visited_expressions'].add(id(expression))

    # Create current node
    if name == const.MAIN_QUERY:
        exp_main: exp.Select = expression.copy()
        exp_main.set("with", None)  # Remove CTE part
        nodes[name] = {
            "name": name,
            "sql": utils.getSQLStr(exp_main, pretty=True),
            "type": "subquery",
        }
    else:
        nodes[name] = {
            "name": name,
            "sql": utils.getSQLStr(expression, pretty=True),
            "type": "subquery"
        }

    # Add parent node connection
    if parent_name:
        edges.append({
            "from": name,
            "to": parent_name,
            "type": "arrow"
        })

    # Handle CTE - only process CTEs with explicit aliases
    ctes_found = list(expression.find_all(exp.CTE))
    for cte in ctes_found:
        if cte.alias:  # Only process CTEs with explicit aliases
            # CTE as independent node, not connected to parent node
            _traverse_ast_simple(cte.this, cte.alias, None, nodes, edges, state, dialect)

    # Handle subqueries
    for subquery in expression.find_all(exp.Subquery):
        # Check if it's a directly connected subquery
        is_direct_child = True
        p = subquery.parent
        while p and p is not expression:
            if isinstance(p, exp.Subquery):
                is_direct_child = False
                break
            p = p.parent

        if is_direct_child:
            # Get subquery name
            subquery_name = None
            if subquery.alias:
                subquery_name = subquery.alias
            elif subquery.parent and hasattr(subquery.parent, 'alias') and subquery.parent.alias:
                subquery_name = subquery.parent.alias
            
            # Only process recursively when there's an explicit alias
            if subquery_name:
                _traverse_ast_simple(subquery.this, subquery_name, name, nodes, edges, state, dialect)

@typechecked
def _fix_cte_connections_simple(nodes: dict, edges: list, ast: exp.Expression) -> list:
    """
    Fix CTE connection relationships, establish connections from CTE to all reference nodes
    
    Args:
        nodes: Node dictionary
        edges: Edge list
        ast: SQL syntax tree
        
    Returns:
        Fixed edge list
    """
    # 1. Identify all CTE nodes
    cte_nodes = set()
    ctes = list(ast.find_all(exp.CTE))
    for cte in ctes:
        if cte.alias:
            cte_nodes.add(cte.alias)
    
    # 2. Analyze CTE reference relationships
    cte_references = _analyze_cte_references(nodes, cte_nodes)
    
    # 3. Add edges for all CTE reference relationships
    for cte_name, ref_nodes in cte_references.items():
        for ref_node_info in ref_nodes:
            edges.append({
                "from": cte_name,
                "to": ref_node_info["node_name"],
                "type": "arrow"
            })
    
    # 4. Detect nodes with out-degree 0, connect to mainquery
    # Calculate out-degree for each node
    out_degrees = {}
    for edge in edges:
        from_node = edge.get("from")
        if from_node:
            out_degrees[from_node] = out_degrees.get(from_node, 0) + 1
    
    # Find nodes with out-degree 0
    nodes_with_zero_out_degree = []
    for node_name in nodes.keys():
        if out_degrees.get(node_name, 0) == 0:
            nodes_with_zero_out_degree.append(node_name)
    
    # Connect nodes with out-degree 0 to mainquery
    for node_name in nodes_with_zero_out_degree:
        edges.append({
            "from": node_name,
            "to": const.MAIN_QUERY,
            "type": "arrow"
        })
    
    return edges

@typechecked
def _analyze_cte_references(nodes: dict, cte_nodes: set) -> dict:
    """
    Analyze CTE reference relationships
    Note: avoid cross-layer connections
    e.g.: a->b->c, should not incorrectly connect a->c
    To avoid this situation, need to check that cte_name is in this sql and cte_sql is not in this sql
    Args:
        nodes: Node dictionary
        cte_nodes: CTE node name set
        
    Returns:
        dict: {cte_name: [{"node_name": str, "cte_sql": str}]} - List of reference node information for each CTE
    """
    cte_references = {cte_name: [] for cte_name in cte_nodes}
    
    for node_name, node_data in nodes.items():
        node_sql = node_data.get("sql", "")
        
        # Detect CTE references
        for cte_name in cte_nodes:
            # Get CTE node SQL
            cte_node = nodes.get(cte_name)
            if not cte_node:
                continue
                
            cte_sql = cte_node.get("sql", "")
            
            # Check if cte_name is in current node's SQL
            if fc.findSQLSubstringPositions(node_sql, cte_name) is not None:
                # Check if cte_sql is not in current node's SQL (avoid cross-layer connections)
                if not fc.findSQLSubstringPositions(node_sql, cte_sql):
                    cte_references[cte_name].append({
                        "node_name": node_name,
                        "cte_sql": cte_sql
                    })
    
    return cte_references

@typechecked
def addKnowledgeSet(flow_chart_data: dict, structured_knowledge: List[dt.StructuredNode]) -> dict:
    # Add annotations field to corresponding subquery nodes
    for knowledge_node in structured_knowledge:
        # Find node with name knowledge_node['name'] in flow_chart
        for node in flow_chart_data['nodes']:
            if node['name'] == knowledge_node['name']:
                # Get node SQL
                node_sql = node.get('sql', '')
                # Use processAnnotationsWithSQL to recalculate position based on subquery SQL
                processed_annotations = fc.processAnnotationsWithSQL(knowledge_node['annotations'], node_sql)
                # Add annotations field
                node['annotations'] = processed_annotations
                break
    
    return flow_chart_data

@typechecked
def addTableNodes(flow_chart_data: dict, sql_script: str) -> dict:
    """
    Add table nodes to flow_chart and establish corresponding connections
    
    Args:
        flow_chart_data (dict): Flowchart data containing "nodes" and "edges"
        sql_script (str): Original SQL script
        
    Returns:
        dict: Enhanced flowchart data
    """
    try:
        # Get database table information
        table_samples = db_api.getTableSampleValue(50)  # Get 50 sample values
        
        # Find nodes with no incoming degree
        nodes_with_incoming = set()
        for edge in flow_chart_data['edges']:
            if isinstance(edge, dict):
                nodes_with_incoming.add(edge['to'])
            else:
                nodes_with_incoming.add(edge[1])
        
        nodes_without_incoming = []
        for node in flow_chart_data['nodes']:
            if node['name'] not in nodes_with_incoming:
                nodes_without_incoming.append(node)
        
        # Only add tables that are used
        used_tables = set()
        for node in nodes_without_incoming:
            node_sql = node.get('sql', '')
            for table_info in table_samples:
                table_name = table_info['table_name']
                if fc.findSQLSubstringPositions(node_sql, table_name):
                    used_tables.add(table_name)
        
        # Create nodes for each used table
        for table_info in table_samples:
            table_name = table_info['table_name']
            if table_name in used_tables:
                # Create table node
                table_node = {
                    "name": table_name,
                    "sql": f"SELECT * FROM {table_name}",  # Add default SQL
                    "type": "table",
                    "table_info": table_info
                }
                
                flow_chart_data['nodes'].append(table_node)
                
                # Establish connections from table to KnowledgeSets, type is line
                for node in nodes_without_incoming:
                    node_sql = node.get('sql', '')
                    if fc.findSQLSubstringPositions(node_sql, table_name):
                        flow_chart_data['edges'].append({
                            "from": table_name,
                            "to": node['name'],
                            "type": "line"
                        })
        
        return flow_chart_data
        
    except Exception as e:
        debugger.error(f"[addTableNodes] Error: {str(e)}\n{traceback.format_exc()}")
        return flow_chart_data


@typechecked
def addSubqueryAnnotations(flow_chart_data: dict, sql_script: str, annotations: List[Dict[str, Any]]) -> dict:
    """
    Add annotations attribute to all nodes with type="subquery"
    
    Args:
        flow_chart_data (dict): Flowchart data containing "nodes" and "edges"
        sql_script (str): Original SQL script
        annotations (List[Dict[str, Any]]): Annotation list
        
    Returns:
        dict: Enhanced flowchart data
    """
    try:
        nodes = flow_chart_data["nodes"]
        
        for node in nodes:
            # Check if it's a subquery node and doesn't have annotations attribute yet
            if node.get("type") == "subquery" and 'annotations' not in node:
                node_sql = node.get("sql", "")
                # Use generic function to process annotations
                node_annotations = fc.processAnnotationsWithSQL(annotations, node_sql)
                # Add found annotations to the node
                node['annotations'] = node_annotations
        
        return flow_chart_data
        
    except Exception as e:
        debugger.error(f"[addSubqueryAnnotations] Error: {str(e)}\n{traceback.format_exc()}")
        return flow_chart_data


@typechecked
def try_listDB() -> List[dt.DBInfo]:
    databases: List[dt.DBInfo] = []
    databases_path = Path(const.DB_ROOT)
    for subdir in databases_path.iterdir():
        if not subdir.is_dir():
            continue

        for file in subdir.iterdir():
            if not file.suffix == '.sqlite':
                continue
            db_name = file.stem  # Remove '.sqlite' suffix
            databases.append(dt.DBInfo(
                name=db_name,
                db_folder=subdir.name,
                db_filepath=str(file)
            ))
        
    return databases

@app.route("/list_db", methods=["POST"])
def listDB():
    try:
        # Traverse all subdirectories under Databases directory
        databases = try_listDB()
        return jsonify({
            "error": None,
            "databases": databases,
        }), 200
    except Exception as e:
        return jsonify({
            "error": f"Failed to list databases: {str(e)}",
            "databases": [],
        }), 500


@app.route("/choose_db", methods=["POST"])
def chooseDB():
    global db_api
    error_msg: Optional[str] = None
    try:
        para = request.get_json()
        db_name = para["db_name"]
        databases = try_listDB()
        db_idx = utils.findIdxInArray(databases, lambda x: x["name"] == db_name)
        if db_idx == -1:
            raise ValueError(f"[chooseDB] Database {db_name} not found.")
        db_info = databases[db_idx]
        db_api.setDBPath(db_info["db_filepath"])
        manager.loadAllQueries(db_name)
    except Exception as e:
        debugger.error(f"[chooseDB] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
        }), 500 if error_msg else 200

@app.route("/get_data_dict", methods=["POST"])
def getDataDict():
    global db_api
    error_msg: Optional[str] = None
    data_descrip: Dict[str, List[dt.ColumnDescrip]] = {}
    data_sample: List[dt.TableSampleValue] = []
    try:
        para = request.get_json()
        num_samples = para["num_samples"]
        data_descrip = db_api.readAllDatabaseDescrip()
        data_sample = db_api.getTableSampleValue(num_samples)
    except Exception as e:
        debugger.error(f"[getDataDict] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "data_descrip": data_descrip,
            "data_sample": data_sample
        }), 500 if error_msg else 200

@app.route("/gen_schema_exp_table", methods=["POST"])
def genSchemaExpTable():
    global db_api, manager, client
    
    error_msg: Optional[str] = None
    data_descrip: Dict[str, List[dt.ColumnDescrip]] = {}
    try:
        para = request.get_json()
        table_name: str = para["table_name"]
        schema_from_db: Dict[str, dt.TableLvProfile] = db_api.getOriginSchema()
        filtered_schema_from_db = {table_name: schema_from_db[table_name]}

        col_names: List[str] = db_api.getColNamesFromOriginSchema(filtered_schema_from_db)
        distinct_col_names = list(set(col_names))
        # @TODO: We assume that the same column name in different tables is the same column, which may not be true
        col_aliases: Dict[str, List[dt.ColumnAliasInfo]] = manager.findAllColumnAlias(distinct_col_names)

        initDebugFile(db_api.debug_folder_path)
        data_descrip = client.genSchemaDictionary(filtered_schema_from_db, col_aliases, db_api.debug_folder_path)
        db_api.saveDatabaseDescrip(data_descrip)
    except Exception as e:
        debugger.error(f"[genSchemaExpTable] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "data_descrip": data_descrip
        }), 500 if error_msg else 200
    
@app.route("/refine_schema", methods=["POST"])
def refineSchema():
    global db_api, client

    error_msg: Optional[str] = None
    refine_res: Optional[dt.ColumnDescrip] = None

    try:
        para = request.get_json()
        table_name: str = para["table_name"]
        col_name: str = para["col_name"]
        partial_desc: str = para["partial_desc"]

        schema_from_db: Dict[str, dt.TableLvProfile] = db_api.getOriginSchema()
        refine_res: dt.ColumnDescrip = client.refineSchema(table_name, col_name, partial_desc, schema_from_db, db_api.debug_folder_path)
        if refine_res['column_description']:
            data_dict = db_api.readDatabaseDescrip(table_name, db_api.schema_path)
            idx = utils.findIdxInArray(data_dict[table_name], lambda x: x['column_name'] == col_name)
            if idx == -1:
                raise ValueError(f"Column {col_name} not found in table {table_name} in schema dictionary")
            data_dict[table_name][idx] = refine_res
            db_api.saveDatabaseDescrip(data_dict)
    except Exception as e:
        debugger.error(f"[refineSchema] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "refine_res": refine_res
        }), 500 if error_msg else 200

@app.route("/ext_know", methods=["POST"])
def extKnow():
    global db_api, client, manager
    error_msg: Optional[str] = None
    know: Optional[dict] = None

    try:
        para = request.get_json()
        mode: Literal["i", "c"] = para["mode"]
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()
        manager.parseAllQueryConcepts()
        know: Dict[str, Any] = client.batchExtractKnowledge(mode, copy.deepcopy(manager.queries), db_descrips, db_api.debug_folder_path)
        # Save knowledge
        km.saveLLMRespKnowFile(know, db_api.know_folder_path)
    except Exception as e:
        debugger.error(f"[extKnow] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "know": know
        }), 500 if error_msg else 200

@app.route("/encode_know", methods=["POST"])
def encodeKnow():
    global db_api, code_retr

    try:
        if code_retr is None:
            code_retr = CodeRetriever()
        know: List[dt.SQLStmtKnow] = km.readLLMRespKnowledgeFile(db_api.know_folder_path)
        know_dict: dt.KnowledgeDict = km.buildKnowledgeDict(know)
        km.saveKnowledgeDict(know_dict, db_api.know_folder_path)
        code_retr.encodeQuery(know_dict)
        code_retr.saveEmbeddings(db_api.know_folder_path)
    except Exception as e:
        debugger.error(f"[encodeKnow] Error: {str(e)}\n{traceback.format_exc()}")
        return jsonify({
            "error": str(e),
        }), 500
    finally:
        return jsonify({
            "error": None,
        }), 200

@app.route("/ext_nl_keyword", methods=["POST"])
def extNLKeyword():
    global db_api, client, manager
    error_msg: Optional[str] = None
    keywords: Optional[List[str]] = None

    try:
        para = request.get_json()
        text: str = para["nl_query"]
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()
        keywords = client.getKeywordsFromNLQ(text, db_descrips, db_api.debug_folder_path)
    except Exception as e:
        debugger.error(f"[extNLKeyword] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "keywords": keywords
        }), 500 if error_msg else 200

@app.route("/retrieve_by_nl_keyword", methods=["POST"])
def retrieveByNLKeyword():
    global db_api, client, code_retr
    error_msg: Optional[str] = None
    results: List[dt.FRQueryLLMResp] = []

    try:
        if code_retr is None:
            code_retr = CodeRetriever()
        if code_retr.sentence_embed is None or code_retr.phrase_embed is None:
            code_retr.loadEmbeddings(db_api.know_folder_path)

        para = request.get_json()
        keywords: List[str] = para["keywords"]
        nl_query: str = para["nl_query"]
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()

        resp_know: List[dt.SQLStmtKnow] = km.readLLMRespKnowledgeFile(db_api.know_folder_path)
        know_dict: dt.KnowledgeDict = km.readKnowledgeDict(db_api.know_folder_path)

        # Directly match the whole NL query with the whole NL description of the existing queries. wq means whole query
        sen_filenames: List[str] = code_retr.retrieveForSentence(nl_query, know_dict, const.TOP_N*2)
        phr_filenames: List[str] = code_retr.retrieveForPhrase(keywords, know_dict, const.TOP_N)
        all_filenames: List[str] = sen_filenames + phr_filenames

        # Map filtered filenames to their SQLStmtKnow
        candidates: List[dt.SQLStmtKnow] = km.filename2SQLStmtKnow(all_filenames, resp_know)

        results = client.filterRerankQuery(candidates, nl_query, db_descrips, db_api.debug_folder_path)
        debugger.info(f"[CodeRetriever.retrieveWithLLMFilter] Filtered down to {len(results)} candidates after LLM filtering")
    except Exception as e:
        debugger.error(f"[retrieveByNLKeyword] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "results": results
        }), 500 if error_msg else 200

@app.route("/rag_sql", methods=["POST"])
def ragSQL():
    global db_api, client
    error_msg: Optional[str] = None
    resp_sql: Optional[str] = None

    try:
        para = request.get_json()
        nl_query: str = para["nl_query"]
        retrieve_res: List[dt.FRQueryLLMResp] = para["retrieve_res"]
        # Get candidates
        resp_know: List[dt.SQLStmtKnow] = km.readLLMRespKnowledgeFile(db_api.know_folder_path)
        candidates: List[dt.SQLStmtKnow] = km.FRQuery2SQLStmtKnow(retrieve_res, resp_know)
        # Get db_descrips
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()
        # Call LLM API
        resp_sql = client.genSQL(nl_query, candidates, db_descrips, db_api.debug_folder_path)
    except Exception as e:
        debugger.error(f"[ragSQL] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "resp_sql": resp_sql
        }), 500 if error_msg else 200

@typechecked
def structureKnow(annotations: List[dt.SQLAnnotation]) -> List[Dict[str, Any]]:
    structured_know: List[dt.StructuredNode] = []
    for anno in annotations:
        idx: int = utils.findIdxInArray(structured_know, lambda x: x["name"] == anno["subquery_name"])
        transformed_anno = dt.SQLAnnotation(
            sql_substring=anno["sql_substring"],
            debug_sql=copy.deepcopy(anno["debug_sql"]),
            clause=anno["clause"],
            concept=copy.deepcopy(anno["concept"]),
            positions=copy.deepcopy(anno["positions"]),
            subquery_name = anno["subquery_name"],
            subquery_sql = anno["subquery_sql"],
            intermediate_result=copy.deepcopy(anno["intermediate_result"]),
            limit_rows=anno.get("limit_rows", None)
        )
        if idx != -1:
            structured_know[idx]["annotations"].append(transformed_anno)
        else:
            structured_know.append(dt.StructuredNode(
                name=anno["subquery_name"],
                sql=anno["subquery_sql"],
                annotations=[transformed_anno]
            ))
    return structured_know

@typechecked
def handleAnnoData(response_data: dict) -> None:
    # 2. Call new function to generate flowchart
    flow_chart_data: Dict[Literal["nodes", "edges"], Any] = generate_sql_flow_chart(response_data)

    struct_know: List[dt.StructuredNode] = structureKnow(response_data['annotations'])

    # 5. Add structured_knowledge as nodes to flow_chart and establish connections
    flow_chart_data = addKnowledgeSet(flow_chart_data, struct_know)

    # 6. Add table nodes and connections
    flow_chart_data = addTableNodes(flow_chart_data, response_data['sql_script'])

    # 7. Add annotations attribute to all nodes with type="subquery"
    flow_chart_data = addSubqueryAnnotations(flow_chart_data, response_data['sql_script'], response_data['annotations'])

    # 8. Add generated flowchart to response data
    response_data['flow_chart'] = flow_chart_data


@app.route("/gen_anno", methods=["POST"])
def genAnno():
    global db_api, client, manager
    error_msg: Optional[str] = None
    script_anno: Dict[str, Any] = {
        "sql_script": "",
        "annotations": []
    }

    try:
        para = request.get_json()
        nl_query: str = para["nl_query"]
        retrieve_res: List[dt.FRQueryLLMResp] = para["retrieve_res"]

        # Important! You should format the SQL string before processing! E.g. change `T1.element NOT IN` to `NOT T1.element IN`. Otherwise, you cannot find the position of the SQL substring!
        resp_sql: str = utils.formatSQLStr(para["resp_sql"])

        # Extract concepts from generated SQL
        manager.clearAllParsedTemp()
        parsed_cncpts: List[dt.ConceptGiven] = manager.parseConceptsInOrder(resp_sql)
        # debugger.info(f"[genAnno] Parsed concepts: {json.dumps(parsed_cncpts, ensure_ascii=False, indent=4)}")

        # Get candidates, which is "filtered" version of resp_know
        resp_know: List[dt.SQLStmtKnow] = km.readLLMRespKnowledgeFile(db_api.know_folder_path)
        candidates: List[dt.SQLStmtKnow] = km.FRQuery2SQLStmtKnow(retrieve_res, resp_know)
        # Get db_descrips
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()
        # Call LLM API
        anno_resp: List[dt.SQLStmtAnnotationResp] = client.genAnnotation(nl_query, resp_sql, parsed_cncpts, candidates, db_descrips, db_api.debug_folder_path)
        # Get annotations
        anno: List[dt.SQLAnnotation] = km.annoResp2Anno(anno_resp, parsed_cncpts, resp_know, resp_sql)
        script_anno = {
            "sql_script": resp_sql,
            "annotations": anno
        }
        handleAnnoData(script_anno)
    except Exception as e:
        debugger.error(f"[genAnno] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify(script_anno), 500 if error_msg else 200

@app.route("/intermediate_res", methods=["POST"])
def intermediateRes():
    global db_api
    error_msg: Optional[str] = None
    inter_res: Optional[dt.IntermediateQueryRes] = None

    try:
        para = request.get_json()
        query_type: dt.InterQueryTypeT = para["query_type"]
        debug_sql: List[str] = para["debug_sql"]
        inter_res = db_api.calIntermediateResult(query_type, debug_sql)
    except Exception as e:
        debugger.error(f"[intermediateRes] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "intermediate_res": inter_res
        }), 500 if error_msg else 200

@app.route("/modify_knowledge", methods=["POST"])
def modifyKnowledge():
    global db_api, client, manager
    error_msg: Optional[str] = None
    refined_sql: str = ""

    try:
        para = request.get_json()
        subquery: dt.StructuredNode = para["subquery"] # Can only modify a single subquery each time.
        downstream_subqueries: List[dt.StructuredNode] = para["downstream_subqueries"]
        full_sql: str = para["full_sql"]
        user_inst: str = para["user_inst"]
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()
        refined_sql = client.modifyKnowledgeLLM(subquery, downstream_subqueries, full_sql, user_inst, db_descrips, db_api.debug_folder_path)
    except Exception as e:
        debugger.error(f"[modifyKnowledge] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "refined_sql": refined_sql,
        }), 500 if error_msg else 200
    
@app.route("/delete_knowledge", methods=["POST"])
def deleteKnowledge():
    global db_api, client, manager
    error_msg: Optional[str] = None
    refined_sql: str = ""

    try:
        para = request.get_json()
        subquery: dt.StructuredNode = para["subquery"] # Can only modify a single subquery each time.
        downstream_subqueries: List[dt.StructuredNode] = para["downstream_subqueries"]
        full_sql: str = para["full_sql"]
        user_inst: str = para["user_inst"] # It is optional. Can be an empty string.
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()
        refined_sql = client.deleteKnowledgeLLM(subquery, downstream_subqueries, full_sql, user_inst, db_descrips, db_api.debug_folder_path)
    except Exception as e:
        debugger.error(f"[deleteKnowledge] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "refined_sql": refined_sql,
        }), 500 if error_msg else 200

@app.route("/add_knowledge", methods=["POST"])
def addKnowledge():
    global db_api, client, manager, code_retr
    error_msg: Optional[str] = None
    refined_sql: str = ""
    filtered_candidates: List[dt.FRQueryLLMResp] = []

    try:
        if code_retr is None:
            code_retr = CodeRetriever()
        if code_retr.sentence_embed is None or code_retr.phrase_embed is None:
            code_retr.loadEmbeddings(db_api.know_folder_path)
        
        para = request.get_json()
        subquery: dt.StructuredNode = para["subquery"]
        downstream_subqueries: List[dt.StructuredNode] = para["downstream_subqueries"]
        full_sql: str = para["full_sql"]
        user_inst: str = para["user_inst"]
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()


        resp_know: List[dt.SQLStmtKnow] = km.readLLMRespKnowledgeFile(db_api.know_folder_path)
        know_dict: dt.KnowledgeDict = km.readKnowledgeDict(db_api.know_folder_path)

        # Directly match the whole NL query with the whole NL description of the existing queries. wq means whole query
        sen_filenames: List[str] = code_retr.retrieveForPhrase([user_inst], know_dict, const.TOP_N*2)

        # Map filtered filenames to their SQLStmtKnow
        candidates: List[dt.SQLStmtKnow] = km.filename2SQLStmtKnow(sen_filenames, resp_know)

        # results = client.filterRerankQuery(candidates, user_inst, db_descrips, db_api.debug_folder_path)

        refined_sql, filtered_candidates = client.addKnowledgeLLM(subquery, downstream_subqueries, full_sql, user_inst, db_descrips, candidates, db_api.debug_folder_path)
    except Exception as e:
        debugger.error(f"[addKnowledge] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "refined_sql": refined_sql,
            "filtered_candidates": filtered_candidates,
        }), 500 if error_msg else 200

@app.route("/fix_grammar", methods=["POST"])
def fixGrammar():
    global db_api, client
    error_msg: Optional[str] = None
    fixed_sql: str = ""

    try:
        para = request.get_json()
        sql_with_error: List[dt.SQLAndErr] = para["sql_with_error"]
        db_descrips: List[dt.TableDescrip] = db_api.getAllDescriptions()
        fixed_sql = client.fixGrammarLLM(sql_with_error, db_descrips, db_api.debug_folder_path)
    except Exception as e:
        debugger.error(f"[fixGrammar] Error: {str(e)}\n{traceback.format_exc()}")
        error_msg = str(e)
    finally:
        return jsonify({
            "error": error_msg,
            "fixed_sql": fixed_sql,
        }), 500 if error_msg else 200

if __name__ == "__main__":
    if code_retr is None:
        code_retr = CodeRetriever()
    app.run(
		host='0.0.0.0',
		port=1022,
		debug=True
	)