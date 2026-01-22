import json
import copy
from typing import Dict, List, Literal, Optional, Union, TypedDict, Tuple
from typeguard import typechecked

import Auxiliary.dataType as dt
import Auxiliary.constant as const
from debugger import debugger

@typechecked
def filteredCandidatesNote() -> str:
    return f"""The items of "filtered_candidates" below should be reordered by the relevance (put the most relevant candidates first). If there are no relevant candidates, you should make "filtered_candidates" an empty list. You should try to avoid selecting semantically duplicate concepts (E.g. If query A has the concept A.X, A.Y, and query B has the concept B.Y, B.Z, and you only want to reuse the concept Y. In that case, you should only select either A.Y or B.Y, but not both)."""

@typechecked
def filterRerankQueryPrompt(nl_query: str, schema_str: str, candidates: List[dt.SQLStmtKnow]) -> str:
    inst = f"""You are an expert in SQL who wants to reuse some code segments from existing SQL scripts to build new queries. You are given a natural language query: "{nl_query}", **{const.PH_SCHEMAS}** and some **{const.PH_CANDIDATES}**. The explanation of each field in the **{const.PH_CANDIDATES}** is:
- sql: The SQL script
- filename: The filename of the SQL script
- nl_description: The natural language description of the SQL script
- concepts: A list of concepts. Each concept has an index, a name, a type ("relation", "calculation", "condition", "dimension", "output"), and a SQL substring to which the concept refers. The concepts serve as domain knowledge that is important for understanding/writing the SQL script, so even if you do not use the whole SQL script, you can still use some of the concepts.

You need to select relevant SQL scripts and/or relevant concepts from the following **{const.PH_CANDIDATES}**. Output in JSON format. {filteredCandidatesNote()}"""

    json_format = """## Output Format

```json
{
    "filtered_candidates": [
        {
            "filename": <String. The filename of the SQL candidate>,
            "use_all": <Bool. Whether to use the entire SQL script>,
            "indices": <List[int]. The list of concept indices that are relevant to the query. You can refer to the `idx` attribute of the each concept item. If use_all is True, this list should be empty.>
        },
        {...},
        ...
    ]
}
```"""
    # Shorten candidates to save tokens
    shorten_candidates = [{
        "sql": c["sql"],
        "filename": c["filename"],
        "nl_description": c["nl_description"],
        "concepts": [{
            "idx": c_cncpt["idx"],
            "name": c_cncpt["name"],
            "type": c_cncpt["type"],
            "sql_substring": c_cncpt["sql_substring"]
        } for c_cncpt in c["concepts"]]
    } for c in candidates]

    candidate_str: str = f"## {const.PH_CANDIDATES}\n\n```json\n" + json.dumps(shorten_candidates, indent=2, ensure_ascii=False) + "\n```"
    prompt = f"{inst}\n\n{json_format}\n\n{schema_str}\n\n{candidate_str}\n\n## Your output"
    return prompt

@typechecked
def filterRerankQueryResp(txt: str) -> List[dt.FRQueryLLMResp]:
    final_res: List[dt.FRQueryLLMResp] = []
    resp: dict = json.loads(txt)
    filtered_candidates: Optional[List[dict]] = resp.get("filtered_candidates")
    if filtered_candidates is None:
        raise ValueError("[filterRerankQueryResp] Response does not contain 'filtered_candidates' field")
    
    for fc in filtered_candidates:
        fc_filename: Optional[str] = fc.get("filename")
        fc_use_all: Optional[bool] = fc.get("use_all")
        fc_indices: Optional[List[int]] = fc.get("indices")
        if fc_filename is None or fc_use_all is None or fc_indices is None:
            debugger.error("[filterRerankQueryResp] Filtered candidates do not contain all required fields: 'filename', 'use_all', and 'indices'")
            continue
        final_res.append(dt.FRQueryLLMResp(
            filename=fc_filename,
            use_all=fc_use_all,
            indices=fc_indices
        ))
    return final_res

@typechecked
def genSQLPrompt_v1(nl_query: str, schema_str: str, candidates: List[dt.SQLStmtKnow]) -> str:
    inst = f"""You are an expert in SQL who wants to reuse some code segments from existing SQL scripts to build new queries. You are given a natural language query: "{nl_query}", **candidates**, and **schemas**. The explanation of each field in the candidates is:
- sql: The SQL script
- filename: The filename of the SQL script
- nl_description: The natural language description of the SQL script
- concepts: A list of concepts. Each concept has a name, a list of aliases, a type (schemas, calculation, condition, profile, output), and a description. The concepts serve as domain knowledge that is important for understanding/writing the SQL script, so even if you do not use the whole SQL script, you can still use some of the concepts.

You need to generate a SQLite script that answers the natural language query, and make annotations for which concepts or queries you use in the generated SQL. You should annotate all parts you directly reuse from existing snippets or concepts. Please note that if you find that you can reuse the entire query instead of just a part of it, prioritize reusing/annotating the queries rather than reusing/annotating the concepts. Output in JSON format like:"""

    json_format = """```json
{
    "gen_sql": "<SQL script using SQLite dialect. If you create subqueries using WITH statement, you need to ensure that each subquery should be used. To make it easier to debug for users, you need to derive an attribute in the SELECT clause first, then use the attribute name in the ORDER BY clause. In other words, you should not use the expression in the ORDER BY clause directly.>",
    "annotations": [
        {
            "sql_substring": <String. Copy a substring in the above 'gen_sql' that you want to annotate. You cannot repeatedly annotate the same substring.>,
            "type": <String. The type of the annotation. It can be 'concept' or 'query'.>,
            "filename": <String. If 'type' is 'query', this field is the filename of the SQL. If 'type' is 'concept', this field should contain the filename of the SQL which contains the concept>,
            "concept_id": <int. The id of the concept in the SQL script. If 'type' is 'query', this field should be -1.>
        },
        {...},
        ...
    ]
}
```"""
    candidates_with_cid = [{
        "sql": c["sql"],
        "filename": c["filename"],
        "nl_description": c["nl_description"],
        "concepts": [{
            **copy.deepcopy(c_cncpt),
            "concept_id": i
        } for i, c_cncpt in enumerate(c["concepts"])]
    } for c in candidates]
    candidate_str: str = "## Candidates\n\n```json\n" + json.dumps(candidates_with_cid, indent=4, ensure_ascii=False) + "\n```"
    prompt = f"{inst}\n\n{json_format}\n\n{candidate_str}\n\n{schema_str}\n\n## Your output"
    return prompt

@typechecked
def genSQLPrompt(nl_query: str, schema_str: str, candidates: List[dt.SQLStmtKnow]) -> str:
    inst = f"""You are an expert in SQL who leverages some code segments from existing SQL scripts to build new queries. You are given a natural language query: "{nl_query}", **{const.PH_SCHEMAS}**, and **{const.PH_CANDIDATES}**. The explanation of each field in the **{const.PH_CANDIDATES}** is:
- sql: The SQL script
- filename: The filename of the SQL script
- nl_description: The natural language description of the SQL script
- concepts: A list of concepts. Each concept has an index, a name, a type ("relation", "calculation", "condition", "dimension", "output"), and a SQL substring to which the concept refers. The concepts serve as domain knowledge that is important for understanding/writing the SQL script, so even if you do not use the whole SQL script, you can still use some of the concepts.

You need to 1) identify which concepts or queries you can leverage to generate SQL; 2) generate a SQLite script that answers the natural language query. Please note that if you find that you can reuse the entire query instead of just a part of it, prioritize reusing the queries rather than reusing the concepts. Output in JSON format like:"""

    json_format = """## Output Format

```json
{
    "gen_sql": "<SQL script using SQLite dialect. If you create subqueries using WITH statement, you need to ensure that each subquery should be used. To make it easier to debug for users, you need to derive an attribute in the SELECT clause first, then use the attribute name in the ORDER BY clause. In other words, you should not use the expression in the ORDER BY clause directly.>"
}
```"""
    
    # Shorten candidates to save tokens
    shorten_candidates = [{
        "sql": c["sql"],
        "filename": c["filename"],
        "nl_description": c["nl_description"],
        "concepts": [{
            "idx": c_cncpt["idx"],
            "name": c_cncpt["name"],
            "type": c_cncpt["type"],
            "sql_substring": c_cncpt["sql_substring"]
        } for c_cncpt in c["concepts"]]
    } for c in candidates]
    candidate_str: str = "## Candidates\n\n```json\n" + json.dumps(shorten_candidates, indent=2, ensure_ascii=False) + "\n```"
    prompt = f"{inst}\n\n{json_format}\n\n{schema_str}\n\n{candidate_str}\n\n## Your output"
    return prompt

@typechecked
def genSQLResp(txt: str) -> str:
    response_json = json.loads(txt)
    gen_sql: Optional[str] = response_json.get("gen_sql")
    if gen_sql is None:
        raise ValueError("Response does not contain 'gen_sql' field")
    return gen_sql

@typechecked
def getKeywordsFromNLQPrompt(nl_query: str, schema_str: str) -> str:
    inst = f"""You are an expert SQL writer. Now you need to extract some keywords from the natural language query written by users: "{nl_query}". Focus on extracting meaningful phrases/concepts rather than individual words. For example, you can prioritize these types of phrases/concepts:
- Complete noun phrases
- Important conditions or constraints
- Key relationships between entities
- Specific measures or attributes
      
You should not extract more than 8 keywords, usually 1-5 keywords are enough. Output in JSON format like:"""

    json_format = """```json
{
    "keywords": <List[str]. The list of keywords extracted from the natural language query. Each keyword should be a single word or a short phrase.>
}
```"""
    prompt = f"{inst}\n\n{json_format}\n\n{schema_str}\n\n## Your output"
    return prompt

@typechecked
def getKeywordsFromNLQResp(txt: str) -> List[str]:
    response_json = json.loads(txt)
    keywords: Optional[List[str]] = response_json.get("keywords")
    if keywords is None:
        raise ValueError("[getKeywordsFromNLQResp] Response does not contain 'keywords' field")
    return keywords

@typechecked
def genAnnotationPromptInstJson(nl_query: str) -> str:
    inst = f"""You are an expert in SQL who leverages some code segments from existing SQL scripts to build new queries. You have written a **{const.PH_SQL}** according to existing SQL scripts (denoted as **{const.PH_CANDIDATES}**) and the natural language query: "{nl_query}". Now you need to identify which part of the written **{const.PH_SQL}** (denoted as **{const.PH_ANNOTATIONS}**) reuses the code segments in **{const.PH_CANDIDATES}**. You should check every annotation, and only mark an annotation as "is_reuse=True" if it directly reuses any existing `sql` or `concepts` in **{const.PH_CANDIDATES}**. Output in JSON format like:"""

    json_format = """```json
{
    "result_annotations": [
        {
            "idx_annotation": <Int. The `idx` value of the annotation.>,
            "is_reuse": <Bool. Whether the annotation reuses any existing SQL or concepts in the candidates>,
            "filename": <String. The filename of the candidate which this annotation reuses. Give an empty string "" if `is_reuse` is False.>,
            "idx_concepts": <Int. If `is_reuse` is False, this field should be -1. If the annotation reuses the whole candidate SQL, this field should be -1. If the annotation reuses part of the candidate SQL, this field should be the `idx` of the `concepts` in the candidate.>,
            "anno_name": <String. Give the annotation a meaningful name. You can reuse and adapt the `name` of `concepts` in the candidates if the annotation reuses part of the candidate SQL. If the annotation reuses the whole candidate SQL, you may think of a new name. If `is_reuse` is False, you can also think of a new name. The name should not be too broad (e.g. "output format"). Try to be specific and relevant to the business context (e.g. "field goals"). If there are several words in a phrase please separate them with whitespace.>,
            "anno_descrip": <String. Explain the annotation using a short NL sentence. You can reuse and adapt the `nl_description` in the candidates if the annotation reuses the whole candidate SQL. If the annotation reuses part of the candidate SQL, you may think of a new description. If `is_reuse` is False, you can also think of a new description.>
        },
        {...},
        ...
    ]
}
```"""

    return f"{inst}\n\n{json_format}"

@typechecked
def genAnnotationPromptShortenAnno(parsed_cncpts: List[dt.ConceptGiven]) -> str:
    shorten_parsed_cncpts = [{
        "idx": c["idx"],
        "type": c["type"],
        "sql_substring": c["sql_substring"],
    } for c in parsed_cncpts]
    anno_str = f"""## {const.PH_ANNOTATIONS}

The explanation of each field in the **{const.PH_ANNOTATIONS}**:
- idx: int. The index of the annotation.
- type: str. It must be one of the following five types: "relation", "calculation", "condition", "dimension", "output".
- sql_substring: str. The SQL substring to which the annotation refers.

The **{const.PH_ANNOTATIONS}** are as follows:

```json
{json.dumps(shorten_parsed_cncpts, indent=2, ensure_ascii=False)}
```
"""
    return anno_str

@typechecked
def genAnnotationPromptShortenCan(candidates: List[dt.SQLStmtKnow]) -> str:
    shorten_candidates = [{
        "sql": c["sql"],
        "filename": c["filename"],
        "nl_description": c["nl_description"],
        "concepts": [{
            "idx": c_cncpt["idx"],
            "name": c_cncpt["name"],
            "type": c_cncpt["type"],
            "sql_substring": c_cncpt["sql_substring"]
        } for c_cncpt in c["concepts"]]
    } for c in candidates]
    candidate_str: str = f"""## {const.PH_CANDIDATES}

The explanation of each field in the **{const.PH_CANDIDATES}**:
- sql: The SQL script
- filename: The filename of the SQL script
- nl_description: The natural language description of the SQL script
- concepts: A list of concepts. Each concept has an index, a name, a type ("relation", "calculation", "condition", "dimension", "output"), and a SQL substring to which the concept refers. The concepts serve as domain knowledge that is important for understanding/writing the SQL script, so even if you do not use the whole SQL script, you can still use some of the concepts.

The **{const.PH_CANDIDATES}** are as follows:

```json
{json.dumps(shorten_candidates, indent=2, ensure_ascii=False)}
```"""
    return candidate_str

@typechecked
def genAnnotationPrompt(nl_query: str, resp_sql: str, parsed_cncpts: List[dt.ConceptGiven], candidates: List[dt.SQLStmtKnow]) -> str:
    inst_json = genAnnotationPromptInstJson(nl_query)
    sql_str = f"""## {const.PH_SQL}\n\n```sql\n{resp_sql}\n```"""
    anno_str = genAnnotationPromptShortenAnno(parsed_cncpts)
    candidate_str = genAnnotationPromptShortenCan(candidates)

    prompt = f"{inst_json}\n\n{sql_str}\n\n{anno_str}\n\n{candidate_str}\n\n## Your output"
    return prompt

@typechecked
def genAnnotationResp(txt: str) -> List[dt.SQLStmtAnnotationResp]:
    response_json = json.loads(txt)
    annotations: Optional[List[dt.SQLStmtAnnotationResp]] = response_json.get("result_annotations")
    if annotations is None:
        raise ValueError("[genAnnotationResp] Response does not contain 'result_annotations' field")
    return annotations

@typechecked
def shortenDownstreamSubqueries(downstream_subqueries: List[dt.StructuredNode]) -> str:
    shorten_ds_sub: List[dict] = [{
        "subquery_name": ds['name'],
        "subquery_sql": ds['sql']
    } for ds in downstream_subqueries]
    shorten_ds_sub_str = f"""## {const.PH_DOWNSTREAM_SUBQUERIES}\n\n```json\n{json.dumps(shorten_ds_sub, indent=2, ensure_ascii=False)}\n```"""
    return shorten_ds_sub_str

@typechecked
def modifyKnowledgeLLMPrompt(subquery: dt.StructuredNode, downstream_subqueries: List[dt.StructuredNode], full_sql: str, user_inst: str, schema_str: str) -> str:
    inst = f"""You are an expert in SQL. You have written a **{const.PH_SQL}** according to the **{const.PH_SCHEMAS}**. Now you need to refine the **{const.PH_SUBQUERY}** "{subquery['name']}" according to the user instruction: "{user_inst}" and the **{const.PH_SCHEMAS}**. Please think step by step: 1) Re-generate the **{const.PH_SUBQUERY}** in SQLite; 2) Make minimum modifications in the **{const.PH_DOWNSTREAM_SUBQUERIES}** to get the whole **{const.PH_SQL}** to work correctly. Output in JSON format like:"""

    json_format = """```json
{
    "result_sql": "<String. The whole SQLite query after refinement>"
}
```"""

    full_sql_info = f"## {const.PH_SQL}\n\n```sql\n{full_sql}\n```"
    subquery_info = f"""## {const.PH_SUBQUERY}

The subquery "{subquery['name']}" is:

```sql
{subquery['sql']}
```"""
    if len(subquery["annotations"]) > 0:
        shorten_anno_info = [{
            "sql_substring": a["sql_substring"],
            "clause": a["clause"],
            "description": a["concept"]["description"],
        } for a in subquery["annotations"]]

        subquery_info += f"""\n\nBesides, the user makes several annotations in this subquery (in the following JSON), which may help you understand why the user wants to refine this subquery. Explanation of each field:
- sql_substring: The SQL substring that the annotation refers to
- clause: The SQL clause where the annotation is located ("select_exps", "distinct", "from_joins", "where", "group", "having", "order", "limit").
- description: The description of the `sql_substring`

```json
{json.dumps(shorten_anno_info, indent=2, ensure_ascii=False)}
```"""

    shorten_ds_sub_str = shortenDownstreamSubqueries(downstream_subqueries)

    prompt = f"{inst}\n\n{json_format}\n\n{full_sql_info}\n\n{schema_str}\n\n{subquery_info}\n\n{shorten_ds_sub_str}\n\n## Your output"
    return prompt

@typechecked
def MDKnowledgeLLMResp(txt: str) -> str:
    """
    M = modifyKnowledgeLLMPrompt\\
    D = deleteKnowledgeLLMPrompt
    """
    response_json = json.loads(txt)
    result_sql: Optional[str] = response_json.get("result_sql")
    if result_sql is None:
        raise ValueError("[MDKnowledgeLLMResp] Response does not contain 'result_sql'")
    return result_sql

@typechecked
def deleteKnowledgeLLMPrompt(subquery: dt.StructuredNode, downstream_subqueries: List[dt.StructuredNode], full_sql: str, user_inst: str, schema_str: str) -> str:
    user_inst_str = f"""the user instruction "{user_inst}", """ if user_inst else ""
    inst = f"""You are an expert in SQL. You have written a **{const.PH_SQL}** according to the **{const.PH_SCHEMAS}**. Now you need to refine the **{const.PH_SQL}** according to the deletion of some code segments by the user, {user_inst_str}and the **{const.PH_SCHEMAS}**. Please think step by step: 1) Infer which part of the code should be removed according to the user-annotated parts (denoted as **{const.PH_DELETED_ANNOTATIONS}**); 2) If the user need to *remove part of code in the subquery*, re-generate the **{const.PH_SUBQUERY}** in SQLite. If the user need to *directly remove the subquery*, just delete the subquery and go to step 3; 3) Make minimum modifications in the **{const.PH_DOWNSTREAM_SUBQUERIES}** to get the whole **{const.PH_SQL}** to work correctly. Output in JSON format like:"""

    json_format = """```json
{
    "result_sql": "<String. The whole SQLite query after refinement>"
}
```"""

    full_sql_info = f"## {const.PH_SQL}\n\n```sql\n{full_sql}\n```"
    subquery_info = f"""## {const.PH_SUBQUERY}

The subquery "{subquery['name']}" is:

```sql
{subquery['sql']}
```"""
    deleted_anno_info: str = f"""## {const.PH_DELETED_ANNOTATIONS}"""
    if len(subquery["annotations"]) == 0:
        deleted_anno_info += f"""\n\nThe user want to *directly remove the subquery* named "{subquery['name']}"."""
    else:
        shorten_deleted_anno = [
            {
                "sql_substring": da["sql_substring"],
                "clause": da["clause"],
                "description": da["concept"]["description"],
            } for da in subquery["annotations"]
        ]
        deleted_anno_info += f"""\n\nThe user want to *remove part of code in the subquery* named "{subquery['name']}". You can infer which part of the code should be removed according to the following deleted annotations in JSON format. Explanation of each field:
- sql_substring: The SQL substring that the annotation refers to
- clause: The SQL clause where the annotation is located ("select_exps", "distinct", "from_joins", "where", "group", "having", "order", "limit").
- description: The description of the `sql_substring`

```json
{json.dumps(shorten_deleted_anno, indent=2, ensure_ascii=False)}
```"""
    
    shorten_ds_sub_str = shortenDownstreamSubqueries(downstream_subqueries)

    prompt = f"{inst}\n\n{json_format}\n\n{full_sql_info}\n\n{schema_str}\n\n{subquery_info}\n\n{deleted_anno_info}\n\n{shorten_ds_sub_str}\n\n## Your output"
    return prompt

@typechecked
def addKnowledgeLLMPrompt(subquery: dt.StructuredNode, downstream_subqueries: List[dt.StructuredNode], full_sql: str, user_inst: str, schema_str: str, candidates: List[dt.SQLStmtKnow]) -> str:
    inst = f"""You are an expert in SQL. You have written a **{const.PH_SQL}** according to the **{const.PH_SCHEMAS}**. Now you need to refine the **{const.PH_SQL}** according to the additional user instruction: "{user_inst}", **{const.PH_SCHEMAS}** and some existing code segments (denoted as **{const.PH_CANDIDATES}**). Please think step by step: 1) Filter and rerank the **{const.PH_CANDIDATES}** according to the relevance to the user instruction; 2) If the user annotates a subquery, she/he may want to add some code in this subquery. In this case, you can try to re-generate the **{const.PH_SUBQUERY}** in SQLite. If the user does not annotate any subquery, you can either add code in a certain subquery, or you can create a new subquery; 3) Make minimum modifications in the **{const.PH_DOWNSTREAM_SUBQUERIES}** to get the whole **{const.PH_SQL}** to work correctly, if you change or add some subqueries in Step 2. Output in JSON format."""

    json_format = f"""## Output Format

In the "filtered_candidates" field shown below, {filteredCandidatesNote()}"""
 
    json_format += """\n\n```json
{
    "result_sql": "<String. The whole SQLite query after refinement>",
    "filtered_candidates": [
        {
            "filename": <String. The filename of the SQL candidate>,
            "use_all": <Bool. Whether to use the entire SQL script>,
            "indices": <List[int]. The list of concept indices that are relevant to the query. You can refer to the `idx` attribute of the each concept item. If use_all is True, this list should be empty.>
        },
        {...},
        ...
    ]
}
```"""

    subquery_info = f"""## {const.PH_SUBQUERY}

The subquery "{subquery['name']}" is:

```sql
{subquery["sql"]}
```"""

    full_sql_info = f"## {const.PH_SQL}\n\n```sql\n{full_sql}\n```"
    shorten_ds_sub_str = shortenDownstreamSubqueries(downstream_subqueries)
    candidate_str: str = genAnnotationPromptShortenCan(candidates)

    prompt = f"{inst}\n\n{json_format}\n\n{full_sql_info}\n\n{schema_str}\n\n{subquery_info}\n\n{candidate_str}\n\n{shorten_ds_sub_str}\n\n## Your output"
    return prompt

@typechecked
def addKnowledgeLLMResp(txt: str) -> Tuple[str, List[dt.FRQueryLLMResp]]:
    response_json = json.loads(txt)
    result_sql: Optional[str] = response_json.get("result_sql")
    if result_sql is None:
        raise ValueError("[addKnowledgeLLMResp] Response does not contain 'result_sql'")
    
    filtered_candidates_json: Optional[List[dict]] = response_json.get("filtered_candidates")
    if filtered_candidates_json is None:
        raise ValueError("[addKnowledgeLLMResp] Response does not contain 'filtered_candidates' field")
    
    filtered_candidates: List[dt.FRQueryLLMResp] = []
    for fc in filtered_candidates_json:
        fc_filename: Optional[str] = fc.get("filename")
        fc_use_all: Optional[bool] = fc.get("use_all")
        fc_indices: Optional[List[int]] = fc.get("indices")
        if fc_filename is None or fc_use_all is None or fc_indices is None:
            debugger.error("[addKnowledgeLLMResp] Filtered candidates do not contain all required fields: 'filename', 'use_all', and 'indices'")
            continue
        filtered_candidates.append(dt.FRQueryLLMResp(
            filename=fc_filename,
            use_all=fc_use_all,
            indices=fc_indices
        ))
    
    return result_sql, filtered_candidates