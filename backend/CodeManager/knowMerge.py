import copy
import json
from typing import Dict, List, Optional, Any, Literal, Set
from typeguard import typechecked
from pathlib import Path

import Auxiliary.utils as utils
import Auxiliary.dataType as dt
from . import flowChart as fc
from debugger import debugger

@typechecked
def readLLMRespKnowledgeFile(know_folder_path: str) -> List[dt.SQLStmtKnow]:
    if not Path(know_folder_path).is_dir():
        raise FileNotFoundError(f"Knowledge folder not found in {know_folder_path}")

    file_path = Path(know_folder_path) / "LLMRespKnowledge.json"
    if not file_path.exists():
        raise FileNotFoundError(f"Knowledge file not found in {know_folder_path}")

    with open(file_path, 'r', encoding='utf-8') as f:
        knowledge = json.load(f)
    return knowledge["sql_statements"]

@typechecked
def saveLLMRespKnowFile(know: Dict[str, Any], know_folder_path: str) -> None:
    Path(know_folder_path).mkdir(parents=True, exist_ok=True)
    file_path = Path(know_folder_path) / "LLMRespKnowledge.json"
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(know, f, ensure_ascii=False, indent=4)

@typechecked
def buildKnowledgeDict(know_list: List[dt.SQLStmtKnow]) -> dt.KnowledgeDict:
    # @TODO: Consider descriptions of each concept

    sentence_lv: Dict[str, List[dt.KnowledgeDictIdx]] = {}
    phrase_lv: Dict[str, List[dt.KnowledgeDictIdx]] = {}
    for know in know_list:
        # Handle nl_description
        if know["nl_description"] not in sentence_lv:
            sentence_lv[know["nl_description"]] = []
        sentence_lv[know["nl_description"]].append(dt.KnowledgeDictIdx(
            filename = know["filename"],
            cncpt_idx = -1  # -1 for sentence level
        ))
        # Handle concepts
        for idx, concept in enumerate(know["concepts"]):
            # Handle each name, alias
            name_aliases: List[str] = [concept["name"]] + concept["alias"]
            for n in name_aliases:
                if n not in phrase_lv:
                    phrase_lv[n] = []
                phrase_lv[n].append(dt.KnowledgeDictIdx(
                    filename = know["filename"],
                    cncpt_idx = idx  # Index of the concept in the concepts list
                ))

    return dt.KnowledgeDict(
        sentence_lv=sentence_lv,
        sentence_lv_keys=list(sentence_lv.keys()),
        phrase_lv=phrase_lv,
        phrase_lv_keys=list(phrase_lv.keys())
    )

@typechecked
def readKnowledgeDict(know_folder_path: str) -> dt.KnowledgeDict:
    file_path = Path(know_folder_path) / "KnowledgeDict.json"
    if not file_path.exists():
        raise FileNotFoundError(f"Knowledge dictionary not found in {know_folder_path}")

    with open(file_path, 'r', encoding='utf-8') as f:
        know_dict = json.load(f)
    return know_dict

@typechecked
def saveKnowledgeDict(know_dict: dt.KnowledgeDict, know_folder_path: str) -> None:
    Path(know_folder_path).mkdir(parents=True, exist_ok=True)
    file_path = Path(know_folder_path) / "KnowledgeDict.json"
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(know_dict, f, ensure_ascii=False, indent=4)

@typechecked
def filename2SQLStmtKnow(all_filenames: List[str], resp_know: List[dt.SQLStmtKnow]) -> List[dt.SQLStmtKnow]:
    filenames_set: Set[str] = set()
    results: List[dt.SQLStmtKnow] = []
    for name in all_filenames:
        if name in filenames_set:
            continue
        filenames_set.add(name)

        find_idx = utils.findIdxInArray(resp_know, lambda x: x["filename"] == name)
        if find_idx == -1:
            raise ValueError(f"[filename2SQLStmtKnow] File not found in response knowledge: {name}")
        result_dict = copy.deepcopy(resp_know[find_idx])
        results.append(result_dict)
        debugger.info(f"[filename2SQLStmtKnow] Selected candidate: {result_dict['filename']} with sql:\n{utils.formatSQLStr(result_dict['sql'])}")

    debugger.info(f"[filename2SQLStmtKnow] Total {len(results)} results selected from {len(all_filenames)} filenames.")
    return results

@typechecked
def FRQuery2SQLStmtKnow(fr_query_res: List[dt.FRQueryLLMResp], candidates: List[dt.SQLStmtKnow]) -> List[dt.SQLStmtKnow]:
    final_res: List[dt.SQLStmtKnow] = []
    for fqr in fr_query_res:
        fc_filename: str = fqr["filename"]
        fc_use_all: bool = fqr["use_all"]
        fc_indices: List[int] = fqr["indices"]

        fc_idx = utils.findIdxInArray(candidates, lambda x: x["filename"] == fc_filename)
        if fc_idx == -1:
            debugger.warning(f"[FRQuery2SQLStmtKnow] Filtered candidate with filename {fc_filename} not found in candidates.")
            continue

        fc_obj = candidates[fc_idx]
        if fc_use_all:
            final_res.append(copy.deepcopy(fc_obj))
        else:
            final_res.append(dt.SQLStmtKnow(
                sql = fc_obj["sql"],
                filename = fc_filename,
                db_id = fc_obj["db_id"],
                nl_description = fc_obj["nl_description"],
                concepts = [copy.deepcopy(cncpt) for fci, cncpt in enumerate(fc_obj["concepts"]) if fci in fc_indices]
            ))
    return final_res

@typechecked
def annoResp2Anno(anno_resp: List[dt.SQLStmtAnnotationResp], parsed_cncpts: List[dt.ConceptGiven], resp_know: List[dt.SQLStmtKnow], resp_sql: str) -> List[dt.SQLAnnotation]:
    final_anno: List[dt.SQLAnnotation] = []

    for ar in anno_resp:
        # Find relevant objects according to the filenames and indices
        idx_in_pc: int = ar["idx_annotation"]
        pc_obj: dt.ConceptGiven = parsed_cncpts[idx_in_pc]
        
        # @TODO: Currently we don't calculate this. If calculate, remember to consider is_reuse = False
        # idx_in_rk: int = utils.findIdxInArray(resp_know, lambda x: x["filename"] == ar["filename"])
        # if idx_in_rk == -1:
        #     raise ValueError(f"[annoResp2Anno] SQLStmtKnow with filename {ar['filename']} not found in response knowledge.")
        # rk_obj: dt.SQLStmtKnow = resp_know[idx_in_rk]

        # Get LiteConcept
        lite_cncpt: dt.LiteConcept = dt.LiteConcept(
            name = ar["anno_name"],
            type = pc_obj["type"],
            description = ar["anno_descrip"],
            is_reuse = ar["is_reuse"]
        )

        # debugger.info(f"[annoResp2Anno] anno_resp: {ar}, idx_in_pc: {idx_in_pc}, pc_obj: {pc_obj})")

        # Get Positions
        sql_substring = pc_obj["sql_substring"]
        _positions = fc.findSQLSubstringPositions(resp_sql, sql_substring)
        positions: Optional[dt.AnnoPosition] = None
        if _positions:
            positions = dt.AnnoPosition(
                start = _positions[0],
                end = _positions[1]
            )
        else:
            raise ValueError(f"[annoResp2Anno] No match found for the {idx_in_pc}-th annotation: {sql_substring}\n\nThe SQL statement is:\n{utils.formatSQLStr(resp_sql)}")

        final_anno.append(dt.SQLAnnotation(
            sql_substring = pc_obj["sql_substring"],
            debug_sql = pc_obj["debug_sql"],
            clause = pc_obj["clause"],
            subquery_name = pc_obj["subquery_name"],
            subquery_sql = pc_obj["subquery_sql"],
            positions = positions,
            concept = lite_cncpt,
            intermediate_result = None, # Will be set in the later request
            limit_rows = None
             # src_sql_stmt_know = copy.deepcopy(rk_obj),
            # src_idx_concept = ar["idx_concepts"]
        ))

    return final_anno