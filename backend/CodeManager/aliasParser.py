import json
import sqlglot
import sqlglot.expressions as SGE
from typing import List, Optional, Dict, Any, Set
from typeguard import typechecked
import random

import Auxiliary.dataType as dt
from debugger import debugger

@typechecked
def sqlList2NodeList(sql_list: List[str]) -> List[SGE.Expression]:
	node_list: List[SGE.Expression] = []
	for sql in sql_list:
		try:
			nodes = sqlglot.parse(sql, read="sqlite")
			node_list += list(filter(lambda x: isinstance(x, SGE.Expression), nodes))
		except Exception as e:
			debugger.error(f"Error parsing SQL: {sql}\nError: {e}")

	return node_list

@typechecked
def findColAlias(node_list: List[SGE.Expression], colname_in_db: List[str]) -> Dict[str, List[dt.ColumnAliasInfo]]:
	col_aliases: Dict[str, List[dt.ColumnAliasInfo]] = {
		c: [] for c in colname_in_db
	}
	json_set: Dict[str, Set[str]] = {
		c: set() for c in colname_in_db
	}
	for node in node_list:
		alias_iter = node.find_all(SGE.Alias)
		for alias_node in alias_iter:
			col_list = list(alias_node.find_all(SGE.Column))
			alias_str = alias_node.sql(dialect="sqlite")
			
			for col_node in col_list:
				if col_node.name not in col_aliases:
					continue
				cai = dt.ColumnAliasInfo(
					alias=alias_node.alias,
					stmt_has_alias=alias_str
				)
				cai_str = json.dumps(cai)
				if cai_str in json_set[col_node.name]:
					continue
				col_aliases[col_node.name].append(cai)
				json_set[col_node.name].add(cai_str)

	return col_aliases

@typechecked
def truncateColAliases(col_aliases: Dict[str, List[dt.ColumnAliasInfo]], max_alias_num: int) -> Dict[str, List[dt.ColumnAliasInfo]]:
	truncated: Dict[str, List[dt.ColumnAliasInfo]] = {}
	for col, aliases in col_aliases.items():
		if len(aliases) > max_alias_num:
			# Try to drop duplicates first
			alias_set: Set[str] = set()
			new_aliases: List[dt.ColumnAliasInfo] = []
			for alias_info in aliases:
				if alias_info["alias"] in alias_set:
					continue
				alias_set.add(alias_info["alias"])
				new_aliases.append(alias_info)
			# If still too many, truncate
			if len(new_aliases) > max_alias_num:
				truncated[col] = random.sample(new_aliases, max_alias_num)
			else:
				truncated[col] = new_aliases
		else:
			truncated[col] = aliases
	return truncated