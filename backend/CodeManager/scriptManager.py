import json
from typing import Dict, List, Optional, Any
from typeguard import typechecked
from pathlib import Path

from debugger import debugger
from Auxiliary.constant import DB_ROOT
import Auxiliary.dataType as dt
import Auxiliary.utils as utils
from . import aliasParser as ap
from .CncptParser import CalCncptParser, ConCncptParser, DimCncptParser, RelCncptParser, OutCncptParser, CncptParser

@typechecked
class ScriptManager:    
    def __init__(self) -> None:
        self.queries: List[dt.QueryInfo] = []
        self.cal_parser = CalCncptParser()
        self.con_parser = ConCncptParser()
        self.dim_parser = DimCncptParser()
        self.rel_parser = RelCncptParser()
        self.out_parser = OutCncptParser()
        self.all_in_one_parser = CncptParser()
    
    def loadAllQueries(self, _db_id: str) -> None:
        meta_files = []
        with open(Path(DB_ROOT) / "Bird-Scripts.json", 'r', encoding='utf-8') as f:
            meta_files = json.load(f)
        if not meta_files or not isinstance(meta_files, list):
            raise ValueError("[ScriptManager.loadAllQueries] No metadata files found in Bird-Scripts.json")

        self.queries = []
        for mf in meta_files:
            if not isinstance(mf, dict) or 'db_id' not in mf or 'difficulty' not in mf or 'question_id' not in mf or 'SQL' not in mf:
                raise ValueError(f"[ScriptManager.loadAllQueries] Invalid metadata format: {mf}")
            if mf['db_id'] != _db_id:
                continue
            query_info: dt.QueryInfo = dt.QueryInfo(
                filename = f"query_{mf['question_id']}.sql",
                content = mf['SQL'],
                db_id = mf['db_id'],
                ori_descrip = mf['question'],
                evidence = mf.get('evidence'),
                parsed_cncpts = None
            )
            self.queries.append(query_info)
        debugger.info(f"Successfully loaded {len(self.queries)} queries")

    def dumpQueries(self, output_path: str) -> None:
        queriesStr = ""
        for q in self.queries:
            content = utils.formatSQLStr(q['content'])
            queriesStr += f"-- File: {q['filename']}\n-- Description: {q['ori_descrip']}\n{content}\n\n"
        
        # Ensure the directory exists
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(queriesStr)

    def dumpEvidence(self, output_path: str) -> None:
        evidenceStr = ""
        for q in self.queries:
            if q['evidence']:
                evidenceStr += f"## File: {q['filename']}\n{q['evidence']}\n\n"
        
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(evidenceStr)

    def findAllColumnAlias(self, column_names: List[str]) -> Dict[str, List[dt.ColumnAliasInfo]]:
        node_list = ap.sqlList2NodeList([q['content'] for q in self.queries])
        col_aliases = ap.findColAlias(node_list, column_names)
        col_aliases = ap.truncateColAliases(col_aliases, 5)
        return col_aliases

    def parseAllQueryConcepts(self) -> None:
        self.clearAllParsedTemp()
        for q in self.queries:
            q['parsed_cncpts'] = self.parseConcepts(q['content'])

    def clearAllParsedTemp(self) -> None:
        self.cal_parser.clearExps()
        self.con_parser.clearExps()
        self.dim_parser.clearExps()
        self.rel_parser.clearExps()
        self.out_parser.clearExps()
        self.all_in_one_parser.clearExps()

    def parseConceptsInOrder(self, sql: str) -> List[dt.ConceptGiven]:
        self.clearAllParsedTemp()
        self.all_in_one_parser.parseOneSQL(sql)
        cncpts: List[dt.ConceptGiven] = []
        idx = 0
        for ds in self.all_in_one_parser.debug_snippets:
            cncpts.append(dt.ConceptGiven(
                idx=idx,
                type=ds["type"],
                sql_substring=ds["exp_str"],
                debug_sql=ds["debug_sql"],
                clause=ds["clause"],
                subquery_name=ds["subquery_name"],
                subquery_sql=ds["subquery_sql"]
            ))
            idx += 1
        self.clearAllParsedTemp()
        return cncpts

    def parseConcepts(self, sql: str) -> List[dt.ConceptGiven]:
        debugger.info(f"parse calculations")
        self.cal_parser.parseOneSQL(sql)
        debugger.info(f"parse conditions")
        self.con_parser.parseOneSQL(sql)
        debugger.info(f"parse dimensions")
        self.dim_parser.parseOneSQL(sql)
        debugger.info(f"parse relations")
        self.rel_parser.parseOneSQL(sql)
        debugger.info(f"parse outputs")
        self.out_parser.parseOneSQL(sql)
        idx = 0
        cncpts: List[dt.ConceptGiven] = []
        for ds in self.cal_parser.debug_snippets:
            cncpts.append(dt.ConceptGiven(
                idx=idx,
                type="calculation",
                sql_substring=ds["exp_str"],
                debug_sql=ds["debug_sql"],
                clause=ds["clause"],
                subquery_name=ds["subquery_name"],
                subquery_sql=ds["subquery_sql"]
            ))
            idx += 1
        for ds in self.con_parser.debug_snippets:
            cncpts.append(dt.ConceptGiven(
                idx=idx,
                type="condition",
                sql_substring=ds["exp_str"],
                debug_sql=ds["debug_sql"],
                clause=ds["clause"],
                subquery_name=ds["subquery_name"],
                subquery_sql=ds["subquery_sql"]
            ))
            idx += 1
        for ds in self.dim_parser.debug_snippets:
            cncpts.append(dt.ConceptGiven(
                idx=idx,
                type="dimension",
                sql_substring=ds["exp_str"],
                debug_sql=ds["debug_sql"],
                clause=ds["clause"],
                subquery_name=ds["subquery_name"],
                subquery_sql=ds["subquery_sql"]
            ))
            idx += 1
        for ds in self.rel_parser.debug_snippets:
            cncpts.append(dt.ConceptGiven(
                idx=idx,
                type="relation",
                sql_substring=ds["exp_str"],
                debug_sql=ds["debug_sql"],
                clause=ds["clause"],
                subquery_name=ds["subquery_name"],
                subquery_sql=ds["subquery_sql"]
            ))
            idx += 1
        for ds in self.out_parser.debug_snippets:
            cncpts.append(dt.ConceptGiven(
                idx=idx,
                type="output",
                sql_substring=ds["exp_str"],
                debug_sql=ds["debug_sql"],
                clause=ds["clause"],
                subquery_name=ds["subquery_name"],
                subquery_sql=ds["subquery_sql"]
            ))
            idx += 1
        self.clearAllParsedTemp()
        return cncpts

if __name__ == "__main__":
    sm = ScriptManager()
    test_sql = """SELECT COUNT(DISTINCT T1.molecule_id)
FROM molecule AS T1
INNER JOIN atom AS T2 ON T1.molecule_id = T2.molecule_id
WHERE T2.label = '+' AND T2.element = (
    SELECT T1.element
    FROM atom AS T1
    INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id
    WHERE T2.label = '+'
    GROUP BY T1.element
    HAVING T2.label = '+'
    ORDER BY COUNT(DISTINCT T1.molecule_id) ASC
    LIMIT 1
)
GROUP BY T1.label
ORDER BY COUNT(DISTINCT T1.molecule_id) DESC
LIMIT 1;"""
    cncpts = sm.parseConcepts(test_sql)
    print(json.dumps(cncpts, ensure_ascii=False, indent=4))


    import sqlparse
    parsed = sqlparse.parse(test_sql)[0]
    parsed.get

"""
[
    {
        "idx": 0,
        "type": "calculation",
        "sql_substring": "COUNT(DISTINCT T1.molecule_id)",
        "debug_sql": [
            "SELECT COUNT(DISTINCT T1.molecule_id) FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element LIMIT 50"
        ]
    },
    {
        "idx": 1,
        "type": "condition",
        "sql_substring": "T2.label = '+'",
        "debug_sql": [
            "SELECT COUNT(*) FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id",
            "SELECT COUNT(*) FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+'"
        ]
    },
    {
        "idx": 2,
        "type": "dimension",
        "sql_substring": "GROUP BY T1.element",
        "debug_sql": [
            "SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element LIMIT 50"
        ]
    },
    {
        "idx": 3,
        "type": "dimension",
        "sql_substring": "GROUP BY T1.label",
        "debug_sql": [
            "SELECT T1.label FROM molecule AS T1 INNER JOIN (SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1) AS T2 ON T1.molecule_id = T2.molecule_id GROUP BY T1.label LIMIT 50"
        ]
    },
    {
        "idx": 4,
        "type": "relation",
        "sql_substring": "FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id",
        "debug_sql": [
            "DROP TABLE IF EXISTS __temp_rowcol_analysis__",
            "CREATE TEMPORARY TABLE __temp_rowcol_analysis__ AS SELECT * FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id",
            "SELECT \n(SELECT COUNT(*) FROM __temp_rowcol_analysis__) as rows,\n(SELECT COUNT(*) FROM pragma_table_info('__temp_rowcol_analysis__')) as columns"
        ]
    },
    {
        "idx": 5,
        "type": "relation",
        "sql_substring": "FROM molecule AS T1 INNER JOIN (SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1) AS T2 ON T1.molecule_id = T2.molecule_id",
        "debug_sql": [
            "DROP TABLE IF EXISTS __temp_rowcol_analysis__",
            "CREATE TEMPORARY TABLE __temp_rowcol_analysis__ AS SELECT * FROM molecule AS T1 INNER JOIN (SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1) AS T2 ON T1.molecule_id = T2.molecule_id",
            "SELECT \n(SELECT COUNT(*) FROM __temp_rowcol_analysis__) as rows,\n(SELECT COUNT(*) FROM pragma_table_info('__temp_rowcol_analysis__')) as columns"
        ]
    },
    {
        "idx": 6,
        "type": "output",
        "sql_substring": "ORDER BY COUNT(DISTINCT T1.molecule_id) ASC",
        "debug_sql": [
            "DROP TABLE IF EXISTS __temp_rownumdet_w__",
            "DROP TABLE IF EXISTS __temp_rownumdet_wo__",
            "CREATE TEMPORARY TABLE __temp_rownumdet_w__ AS SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC",     
            "CREATE TEMPORARY TABLE __temp_rownumdet_wo__ AS SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element",
            "SELECT * FROM __temp_rownumdet_w__ LIMIT 50",
            "SELECT * FROM __temp_rownumdet_wo__ LIMIT 50",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_w__",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_wo__"
        ]
    },
    {
        "idx": 7,
        "type": "output",
        "sql_substring": "LIMIT 1",
        "debug_sql": [
            "DROP TABLE IF EXISTS __temp_rownumdet_w__",
            "DROP TABLE IF EXISTS __temp_rownumdet_wo__",
            "CREATE TEMPORARY TABLE __temp_rownumdet_w__ AS SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1",
            "CREATE TEMPORARY TABLE __temp_rownumdet_wo__ AS SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC",    
            "SELECT * FROM __temp_rownumdet_w__ LIMIT 50",
            "SELECT * FROM __temp_rownumdet_wo__ LIMIT 50",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_w__",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_wo__"
        ]
    },
    {
        "idx": 8,
        "type": "output",
        "sql_substring": "ORDER BY COUNT(DISTINCT T1.molecule_id) DESC",
        "debug_sql": [
            "DROP TABLE IF EXISTS __temp_rownumdet_w__",
            "DROP TABLE IF EXISTS __temp_rownumdet_wo__",
            "CREATE TEMPORARY TABLE __temp_rownumdet_w__ AS SELECT COUNT(DISTINCT T1.molecule_id) FROM molecule AS T1 INNER JOIN (SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1) AS T2 ON T1.molecule_id = T2.molecule_id GROUP BY T1.label ORDER BY COUNT(DISTINCT T1.molecule_id) DESC",
            "CREATE TEMPORARY TABLE __temp_rownumdet_wo__ AS SELECT COUNT(DISTINCT T1.molecule_id) FROM molecule AS T1 INNER JOIN (SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1) AS T2 ON T1.molecule_id = T2.molecule_id GROUP BY T1.label",
            "SELECT * FROM __temp_rownumdet_w__ LIMIT 50",
            "SELECT * FROM __temp_rownumdet_wo__ LIMIT 50",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_w__",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_wo__"
        ]
    },
    {
        "idx": 9,
        "type": "output",
        "sql_substring": "LIMIT 1",
        "debug_sql": [
            "DROP TABLE IF EXISTS __temp_rownumdet_w__",
            "DROP TABLE IF EXISTS __temp_rownumdet_wo__",
            "CREATE TEMPORARY TABLE __temp_rownumdet_w__ AS SELECT COUNT(DISTINCT T1.molecule_id) FROM molecule AS T1 INNER JOIN (SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1) AS T2 ON T1.molecule_id = T2.molecule_id GROUP BY T1.label ORDER BY COUNT(DISTINCT T1.molecule_id) DESC LIMIT 1",
            "CREATE TEMPORARY TABLE __temp_rownumdet_wo__ AS SELECT COUNT(DISTINCT T1.molecule_id) FROM molecule AS T1 INNER JOIN (SELECT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' GROUP BY T1.element ORDER BY COUNT(DISTINCT T1.molecule_id) ASC LIMIT 1) AS T2 ON T1.molecule_id = T2.molecule_id GROUP BY T1.label ORDER BY COUNT(DISTINCT T1.molecule_id) DESC",
            "SELECT * FROM __temp_rownumdet_w__ LIMIT 50",
            "SELECT * FROM __temp_rownumdet_wo__ LIMIT 50",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_w__",
            "SELECT COUNT(*) AS rows FROM __temp_rownumdet_wo__"
        ]
    }
]


"""