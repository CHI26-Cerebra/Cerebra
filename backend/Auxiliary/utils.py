import json
import nanoid
import sqlglot
import sqlglot.expressions as SGE
from typing import List, Dict, Optional, Tuple, Union, Literal, Callable, Any, Set
from typeguard import typechecked

# Don't import Literal from sqlglot.expressions, it will cause import conflict with typing.Literal!
from debugger import debugger

# Do not change the placing order of these items! Because we will use the index.
# If you really need to change the list, you may append items to the tail.
# TODO: "remove_quota", "trim_all_space"

@typechecked
def genNanoid(outputLen: int = 10) -> str:
    lower = "abcdefghijklmnopqrstuvwxyz"
    upper = lower.upper()
    # other = "_"
    alphabet = lower + upper # + other
    return nanoid.generate(alphabet, outputLen)

@typechecked
def obj2FmtJson(obj: Any) -> str:
    return json.dumps(obj, indent=4, ensure_ascii=False)

@typechecked
def getSQLStr(exp: SGE.Expression, dialect: str = "sqlite", pretty: bool = False) -> str:
    return exp.sql(dialect) if not pretty else exp.sql(dialect, pretty=True)

@typechecked
def sqlStr2Tree(sql: str, dialect: str = "sqlite") -> SGE.Expression:
    return sqlglot.parse_one(sql, read=dialect)

@typechecked
def formatSQLStr(sql: str, dialect: str = "sqlite", pretty: bool = True) -> str:
    """
    Format the SQL string using sqlglot's parse_one function.
    """
    try:
        parsed = sqlStr2Tree(sql, dialect)
        content = parsed.sql(dialect, pretty=pretty)
        content = content.strip()
        content = content + ';' if not content.endswith(';') else content
        return content
    except Exception as e:
        debugger.error(f"Error formatting SQL: {e}")
        return sql

@typechecked
def replaceSpecial(input_str: str) -> str:
    """Format strings when writing code, need to escape double quotes (") 
    since the code uses same character, single quotes are fine (')"""
    res = input_str.replace('\\', '\\\\').replace('"', '\\"')
    return res

@typechecked
def findInArray(arr: List[Dict[str, str]], key: str, value: str) -> bool:
    for item in arr:
        if item.get(key) == value:
            return True
    return False

@typechecked
def findIdxInArray(arr: List[Dict[str, Any]], fn: Callable[[Dict[str, Any]], bool]) -> int:
    for i, item in enumerate(arr):
        if fn(item):
            return i
    return -1

@typechecked
def toCamelCase(s: str) -> str:
    s = s.lower()
    split_res = s.split("_")
    if len(split_res) == 1:
        return s
    else:
        return split_res[0] + "".join(word.capitalize() for word in split_res[1:])

@typechecked
def nodeSelectAppend(node: SGE.Select, ins_exps: List[SGE.Expression]) -> None:
    node.select(*ins_exps, append=True, dialect="sqlite", copy=False)

@typechecked
def nodeSelect(node: SGE.Select, ins_exps: List[SGE.Expression]) -> None:
    node.select(*ins_exps, append=False, dialect="sqlite", copy=False)

@typechecked
def nodeWhere(node: SGE.Select, exp: SGE.Expression) -> None:
    node.where(exp, append=False, dialect="sqlite", copy=False)

@typechecked
def nodeHaving(node: SGE.Select, exp: SGE.Expression) -> None:
    node.having(exp, append=False, dialect="sqlite", copy=False)

@typechecked
def nodeLimit(node: SGE.Select, limit_num: int) -> None:
    node.limit(limit_num, dialect="sqlite", copy=False)

@typechecked
def _extractTableReferences(node: SGE.Expression) -> Set[str]:
    """Extract all table names referenced in the node"""
    tables = set()
    
    # Traverse all Table nodes
    for table_node in node.find_all(SGE.Table):
        if table_node.name:
            tables.add(table_node.name.lower())
    
    # Traverse all Identifier nodes (possibly table alias references)
    for identifier in node.find_all(SGE.Identifier):
        if identifier.parent and isinstance(identifier.parent, SGE.Column):
            # This is the table name part in column reference
            if identifier.parent.table:
                tables.add(identifier.parent.table.lower())
    
    # Handle cases where table names are directly referenced in IN clauses
    # e.g.: column IN table_name or column IN (SELECT ... FROM table_name)
    for in_node in node.find_all(SGE.In):
        # Check right-hand expression of IN clause
        node_field = in_node.args.get("field")
        if isinstance(node_field, SGE.Column):
            tables.add(node_field.name.lower())

    return tables

@typechecked
def _collectCtesFromWith(with_clause: SGE.With) -> Dict[str, SGE.CTE]:
    """Collect all CTE definitions from WITH clause"""
    ctes = {}
    if with_clause and with_clause.expressions:
        for cte in with_clause.expressions:
            if isinstance(cte, SGE.CTE) and cte.alias:
                ctes[cte.alias.lower()] = cte
    return ctes

@typechecked
def _resolveCteDependencies(needed_ctes: Set[str], all_ctes: Dict[str, SGE.CTE]) -> List[SGE.CTE]:
    """解析CTE依赖关系，返回按依赖顺序排列的CTE列表"""
    resolved = []
    resolved_names = set()
    
    def resolve_cte(cte_name: str):
        if cte_name in resolved_names or cte_name not in all_ctes:
            return
        
        cte = all_ctes[cte_name]
        # 找到这个CTE依赖的其他CTE
        cte_tables = _extractTableReferences(cte)
        
        # 先解析依赖的CTE
        for dep_table in cte_tables:
            if dep_table in all_ctes and dep_table not in resolved_names:
                resolve_cte(dep_table)
        
        # 然后添加当前CTE
        resolved.append(cte)
        resolved_names.add(cte_name)
    
    # 解析所有需要的CTE
    for cte_name in needed_ctes:
        resolve_cte(cte_name)
    
    return resolved

@typechecked
def getSelfContainedSQL(subquery: Union[SGE.Select, SGE.Union], full_tree: Union[SGE.Select, SGE.Union]) -> str:
    """Add the CTE definition of the subquery to avoid compile errors"""
    """
    给定一个子查询和完整的查询树，返回包含必要CTE定义的自包含SQL。
    
    Args:
        subquery: 需要提取的子查询
        full_tree: 包含CTE定义的完整查询树
    
    Returns:
        自包含的SQL字符串
    """
    
    # 1. 提取子查询中引用的表名
    referenced_tables = _extractTableReferences(subquery)
    
    # 2. 找到子查询作用域内的所有CTE定义
    # available_ctes = _findAllCtesInScope(full_tree, subquery)
    all_ctes = {}
    if isinstance(full_tree, SGE.Select) and full_tree.args.get("with"):
        with_clause = full_tree.args["with"]
        all_ctes = _collectCtesFromWith(with_clause)
    
    # 3. 确定需要的CTE（子查询引用的且在作用域内定义的）
    needed_cte_names = referenced_tables.intersection(set(all_ctes.keys()))
    
    # 4. 解析CTE依赖关系
    ordered_ctes = _resolveCteDependencies(needed_cte_names, all_ctes)

    # 5. 构建最终的SQL
    if not ordered_ctes:
        # 没有需要的CTE，直接返回子查询
        return getSQLStr(subquery)
    
    # 创建WITH子句
    with_clause = SGE.With(expressions=ordered_ctes)
    
    # 创建新的SELECT语句，包含WITH子句
    new_select = subquery.copy()
    new_select.set("with", with_clause)

    return getSQLStr(new_select)

@typechecked
def getSCSQLFromStrs(subquery: str, full_query: str, dialect: str = "sqlite") -> str:
    subquery_ast = sqlStr2Tree(subquery, dialect)
    full_query_ast = sqlStr2Tree(full_query, dialect)
    return getSelfContainedSQL(subquery_ast, full_query_ast)    

@typechecked
def descrip2List(description: List[tuple]) -> List[str]:
    """
    It is like: [('atom_id', None, None, None, None, None, None), ('molecule_id', None, None, None, None, None, None), ('element', None, None, None, None, None, None), ('molecule_id:1', None, None, None, None, None, None), ('label', None, None, None, None, None, None)] --> ["atom_id", "molecule_id", "element", "molecule_id:1", "label"]
    """
    return [item[0] for item in description]

if __name__ == "__main__":
    sql = """
    WITH 
        users_adult AS (
            SELECT id, name, age FROM users WHERE age >= 18
        ),
        orders_recent AS (
            SELECT user_id, order_date, amount 
            FROM orders 
            WHERE order_date >= '2024-01-01'
        ),
        user_orders AS (
            SELECT u.name, o.amount
            FROM users_adult u
            JOIN orders_recent o ON u.id = o.user_id
        )
    SELECT 
        name,
        (SELECT COUNT(*) FROM user_orders uo WHERE uo.name = u.name) as order_count
    FROM users_adult u
    WHERE u.age > 25
    """

    sql2 = """WITH non_carcinogenic_unbonded_elements AS (
	SELECT T1.element,
		COUNT(DISTINCT T1.molecule_id) AS molecule_count
	FROM atom AS T1
		INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id
	WHERE T2.label = '-'
		AND NOT T1.element IN (
			SELECT DISTINCT T3.element
			FROM atom AS T3
				INNER JOIN connected AS T4 ON T3.atom_id = T4.atom_id
		)
	GROUP BY T1.element
),
least_common_carcinogenic_element AS (
	SELECT T2.element,
		COUNT(DISTINCT T2.molecule_id) AS carcinogenic_molecule_count
	FROM molecule AS T1
		INNER JOIN atom AS T2 ON T1.molecule_id = T2.molecule_id
	WHERE T1.label = '+'
	GROUP BY T2.element
	ORDER BY carcinogenic_molecule_count ASC
	LIMIT 1
)
SELECT (
		SELECT SUM(molecule_count)
		FROM non_carcinogenic_unbonded_elements
	) AS non_carcinogenic_unbonded_count,
	(
		SELECT COUNT(DISTINCT T1.molecule_id)
		FROM molecule AS T1
			INNER JOIN atom AS T2 ON T1.molecule_id = T2.molecule_id
		WHERE T1.label = '+'
			AND T2.element = (
				SELECT element
				FROM least_common_carcinogenic_element
			)
	) AS carcinogenic_with_least_common_element_count;
"""
    
    # 解析完整查询
    # full_tree = sqlglot.parse_one(sql)
    full_tree = sqlStr2Tree(sql2)
    
    # 假设我们要提取的子查询是WHERE子句中的子查询
    # 这里需要遍历找到目标子查询
    # subquery = None
    # for node in full_tree.walk():
    #     if isinstance(node, SGE.Select) and node.find(SGE.Table):
    #         table = node.find(SGE.Table)
    #         if table and table.name and table.name.lower() == "user_orders":
    #             subquery = node
    #             break

    subquery = sqlStr2Tree(getSQLStr(full_tree.expressions[1].this.this))
    
    if subquery:
        result = getSelfContainedSQL(subquery, full_tree)
        print("Subquery:")
        print(getSQLStr(subquery))
        print("Self-contained SQL:")
        print(formatSQLStr(result))

    print("========================")

    sub1 = """SELECT COUNT(DISTINCT T2.molecule_id) AS carcinogenic_count FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' AND T1.element = (SELECT element FROM least_common_element_in_carcinogenic)"""
    full = """WITH non_carcinogenic_non_bonding AS (\n  SELECT\n    COUNT(DISTINCT T2.molecule_id) AS non_carcinogenic_count\n  FROM atom AS T1\n  INNER JOIN molecule AS T2\n    ON T1.molecule_id = T2.molecule_id\n  WHERE\n    T2.label = '-'\n    AND NOT T1.element IN (\n      SELECT DISTINCT\n        T3.element\n      FROM atom AS T3\n      INNER JOIN connected AS T4\n        ON T3.atom_id = T4.atom_id\n    )\n), least_common_element_in_carcinogenic AS (\n  SELECT\n    T1.element\n  FROM atom AS T1\n  INNER JOIN molecule AS T2\n    ON T1.molecule_id = T2.molecule_id\n  WHERE\n    T2.label = '+'\n  GROUP BY\n    T1.element\n  ORDER BY\n    COUNT(DISTINCT T2.molecule_id) ASC\n  LIMIT 1\n), carcinogenic_with_least_common_element AS (\n  SELECT\n    COUNT(DISTINCT T2.molecule_id) AS carcinogenic_count\n  FROM atom AS T1\n  INNER JOIN molecule AS T2\n    ON T1.molecule_id = T2.molecule_id\n  WHERE\n    T2.label = '+'\n    AND T1.element = (\n      SELECT\n        element\n      FROM least_common_element_in_carcinogenic\n    )\n)\nSELECT\n  non_carcinogenic_count,\n  carcinogenic_count\nFROM non_carcinogenic_non_bonding, carcinogenic_with_least_common_element;"""


    full2 = """WITH elements_not_bonded AS (
  SELECT DISTINCT
    T.element
  FROM atom AS T
  WHERE
    NOT T.element IN (
      SELECT DISTINCT
        T1.element
      FROM atom AS T1
      INNER JOIN connected AS T2
        ON T1.atom_id = T2.atom_id
    )
), non_carcinogenic_molecules_with_unbonded_elements AS (
  SELECT DISTINCT
    T2.molecule_id
  FROM atom AS T1
  INNER JOIN molecule AS T2
    ON T1.molecule_id = T2.molecule_id
  WHERE
    T1.element IN elements_not_bonded AND T2.label = '-'
)
SELECT
  COUNT(non_carcinogenic_molecules_with_unbonded_elements.molecule_id) AS molecule_count
FROM non_carcinogenic_molecules_with_unbonded_elements;"""

    sub2 = """SELECT DISTINCT
    T2.molecule_id
  FROM atom AS T1
  INNER JOIN molecule AS T2
    ON T1.molecule_id = T2.molecule_id
  WHERE
    T1.element IN elements_not_bonded AND T2.label = '-';"""

    result = getSCSQLFromStrs(sub2, full2)
    print("Self-contained SQL:")
    print(formatSQLStr(result))
    