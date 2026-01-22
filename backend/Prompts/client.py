import os
import copy
import json
from datetime import datetime
import requests
import traceback
from pathlib import Path
from openai import OpenAI, NotGiven, NOT_GIVEN
from typing import Dict, List, Literal, Any, Optional, Union, Tuple
from typeguard import typechecked

from . import extractNLKnow as extNLKnow
from . import ragPrompt as rp
from . import comNL2SQL as cnl2s
from debugger import debugger, debugInfo2File
import Auxiliary.dataType as dt
import Auxiliary.utils as utils 

@typechecked
class LLMClient:
    def __init__(self, option: str) -> None:
        self.api_key: Optional[str] = None
        self.model_name: Optional[str] = None
        self.base_url: Optional[str] = None
        self.temperature: Union[float, NotGiven] = NOT_GIVEN
        if option == 'dd':
            self.api_key = os.environ.get("DEEPSEEK_API_KEY")
            self.model_name = "deepseek-chat"
            self.base_url = "https://api.deepseek.com"
            self.temperature = 0.0
        elif option == 'kg':
            self.api_key = os.environ.get("KIMI_GROQ_KEY")
            self.model_name = "moonshotai/kimi-k2-instruct"
            self.base_url = "https://api.groq.com/openai/v1"
            self.temperature = 0.6
        elif option == 'qw':
            """
            `qwen3-coder-480b-a35b-instruct` and `qwen3-coder-plus` have the similar performance, but the former is open-source and more expensive.
            `qwen-plus-2025-07-28` (Qwen3 Series) is the cheapest and has the same performance.
            """
            self.api_key = os.environ.get("QWEN_KEY")
            # self.model_name = "qwen3-coder-plus" # Or "qwen3-coder-plus-2025-07-22"
            self.model_name = "qwen-plus-2025-07-28" # "qwen-plus-2025-07-28" # Or "qwen3-235b-a22b-instruct-2507" Or "qwen-plus-latest"
            self.base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
            self.temperature = 0.0
        elif option == 'zp':
            self.api_key = os.environ.get("ZHIPU_API_KEY")
            self.model_name = "glm-4.5"
            self.base_url = "https://open.bigmodel.cn/api/paas/v4/"
            self.temperature = 0.7
        else:
            raise ValueError("Invalid option for LLMClient. Use 'dd' for DeepSeek or 'kg' for Kimi.")
        debugger.info(f"Using model {self.model_name} and base URL {self.base_url}")
        self.llm_instance = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def getAvailableModels(self) -> Dict[str, Any]:
        """Get available model list from current API provider"""
        try:
            models = self.llm_instance.models.list()
            available_models = []
            for model in models.data:
                created_time = datetime.fromtimestamp(model.created).strftime('%Y-%m-%d %H:%M:%S')
                available_models.append({
                    "id": model.id,
                    "object": model.object,
                    "created": created_time,
                    "created_timestamp": model.created,
                    "owned_by": model.owned_by
                })
            
            return {
                "status": "success",
                "models": available_models,
                "count": len(available_models),
                "current_model": self.model_name
            }
        except Exception as e:
            debugger.error(f"Error getting available models: {e}\n{traceback.format_exc()}")
            return {
                "status": "error",
                "message": str(e),
                "current_model": self.model_name
            }
    
    def printAvailableModels(self) -> None:
        """Print available model list to console"""
        result = self.getAvailableModels()
        if result["status"] == "success":
            print(f"\nCurrent model: {result['current_model']}")
            print(f"Total available models: {result['count']}")
            print("\nAvailable models list:")
            print("-" * 60)
            for model in result["models"]:
                print(f"Model ID: {model['id']}")
                print(f"Type: {model['object']}")
                print(f"Created time: {model['created']}")
                print(f"Owner: {model['owned_by']}")
                print("-" * 60)
        else:
            print(f"Failed to get model list: {result['message']}")


    def getBalanceStr(self) -> str:
        balance_info = self.getBalance()
        if balance_info["status"] == "success":
            balance_info = balance_info["balance_info"]["balance_infos"][0]
            return f"Balance: total balance {balance_info['total_balance']}, granted balance {balance_info['granted_balance']}, topped_up_balance {balance_info['topped_up_balance']}"
        else:
            return "Failed to retrieve balance information."

    def getBalance(self) -> Dict[str, Any]:
        url = "https://api.deepseek.com/user/balance"
        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.api_key}'
        }
        payload = {}
        response = requests.request("GET", url, headers=headers, data=payload)
        if response.status_code == 200:
            return {
                "status": "success",
                "balance_info": response.json()
            }
        else:
            debugger.warning(f"Failed to get balance: {response.status_code} - {response.text}")
            return {
                "status": "error",
                "balance_info": {}
            }
        
    def genSchemaDictionary(self, schema_from_db: Dict[str, dt.TableLvProfile], col_aliases: Dict[str, List[dt.ColumnAliasInfo]], debug_folder_path: str) -> Dict[str, List[dt.ColumnDescrip]]:
        prompt_dict: Dict[str, str] = extNLKnow.promptSchemaExplanation(schema_from_db, col_aliases)
        data_dict: Dict[str, List[dt.ColumnDescrip]] = {}
        for table_name, prompt in prompt_dict.items(): 
            debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            try:
                response = self.llm_instance.chat.completions.create(
                    model=self.model_name,
                    temperature=self.temperature,
                    messages=[
                        {"role": "user", "content": prompt},
                    ],
                    stream=False,
                    response_format={
                        'type': 'json_object'
                    }
                )
                txt = response.choices[0].message.content
                debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
                data_dict[table_name] = extNLKnow.respSchemaExplanation(txt)
            except Exception as e:
                debugger.error(f"Error in LLMClient.genSchemaDictionary: {e}\n{traceback.format_exc()}")
        return data_dict

    def refineSchema(self, table_name: str, col_name: str, partial_desc: str, schema_from_db: Dict[str, dt.TableLvProfile], debug_folder_path: str) -> dt.ColumnDescrip:
        prompt = extNLKnow.promptRefineSchema(schema_from_db, table_name, col_name, partial_desc)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        res: dt.ColumnDescrip = dt.ColumnDescrip(
            column_name=col_name,
            column_description="",
            value_description=None,
        )
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            res = extNLKnow.respRefineSchema(txt, col_name)
        except Exception as e:
            debugger.error(f"Error in LLMClient.refineSchema: {e}\n{traceback.format_exc()}")
        finally:
            return res

    def batchExtractKnowledge(self, option: Literal["i", "c"], sql_statements: List[dt.QueryInfo], db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> Dict[str, Any]:
        res = {
            "sql_statements": []
        }
        Path(debug_folder_path).mkdir(parents=True, exist_ok=True)
        debugFile = str(Path(debug_folder_path, "LLMRespKnowledge_backup.json"))
        if option == "c":
            if Path(debugFile).exists():
                with open(debugFile, 'r', encoding='utf-8') as f:
                    res = json.load(f)
            else:
                debugger.warning(f"Debug file {debugFile} does not exist. Initializing a new knowledge extraction.")
        for ss in sql_statements:
            if option == "c" and utils.findInArray(res["sql_statements"], "filename", ss["filename"]):
                continue
            formatted = utils.formatSQLStr(ss["content"], pretty=False)
            resp = self.extractKnowledge(formatted, db_descrips, ss["parsed_cncpts"], debug_folder_path)
            res_stmt = {
                "sql": formatted,
                "filename": ss["filename"],
                "db_id": ss["db_id"],
                **resp
            }
            res["sql_statements"].append(res_stmt)
            # Write to file in time
            with open(debugFile, 'w', encoding='utf-8') as f:
                json.dump(res, f, indent=4, ensure_ascii=False)
                f.close()
        return res

    def extractKnowledge(self, full_sql_script: str, db_descrips: List[dt.TableDescrip], parsed_cncpts: List[dt.ConceptGiven], debug_folder_path: str) -> dt.ExtKnowLLMResp:
        resp = dt.ExtKnowLLMResp(
            nl_description="",
            concepts=[]
        )
        try:
            prompt = extNLKnow.promptENK(full_sql_script, db_descrips, parsed_cncpts)
            debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            resp = extNLKnow.respENK(txt, parsed_cncpts)
        except Exception as e:
            debugger.error(f"Error in LLMClient.extractKnowledge: {e}\n{traceback.format_exc()}")
        finally:
            return resp
        
    def getKeywordsFromNLQ(self, nl_query: str, db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> List[str]:
        schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = rp.getKeywordsFromNLQPrompt(nl_query, schema_str)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        keywords: List[str] = []
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            keywords = rp.getKeywordsFromNLQResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.getKeywordsFromNLQ: {e}\n{traceback.format_exc()}")
        finally:
            return keywords

    def filterRerankQuery(self, candidates: List[dt.SQLStmtKnow], nl_query: str, db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> List[dt.FRQueryLLMResp]:
        schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = rp.filterRerankQueryPrompt(nl_query, schema_str, candidates)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        final_res: List[dt.FRQueryLLMResp] = []
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            final_res = rp.filterRerankQueryResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.filterRerankQuery: {e}\n{traceback.format_exc()}")
        finally:
            return final_res
        
    def genSQL(self, nl_query: str, candidates: List[dt.SQLStmtKnow], db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> str:
        schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = rp.genSQLPrompt(nl_query, schema_str, candidates)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        sql_script: str = ""
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            sql_script = rp.genSQLResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.genSQL: {e}\n{traceback.format_exc()}")
        finally:
            return sql_script
        
    def genAnnotation(self, nl_query: str, resp_sql: str, parsed_cncpts: List[dt.ConceptGiven], candidates: List[dt.SQLStmtKnow], db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> List[dt.SQLStmtAnnotationResp]:
        # schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = rp.genAnnotationPrompt(nl_query, resp_sql, parsed_cncpts, candidates)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        anno: List[dt.SQLStmtAnnotationResp] = []
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            anno = rp.genAnnotationResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.genAnnotation: {e}\n{traceback.format_exc()}")
        finally:
            return anno
        
    def modifyKnowledgeLLM(self, subquery: dt.StructuredNode, downstream_subqueries: List[dt.StructuredNode], full_sql: str, user_inst: str, db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> str:
        schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = rp.modifyKnowledgeLLMPrompt(subquery, downstream_subqueries, full_sql, user_inst, schema_str)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        refined_sql: str = ""
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            refined_sql = rp.MDKnowledgeLLMResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.modifyKnowledgeLLM: {e}\n{traceback.format_exc()}")
            refined_sql = ""
        finally:
            return refined_sql

    def deleteKnowledgeLLM(self, subquery: dt.StructuredNode, downstream_subqueries: List[dt.StructuredNode], full_sql: str, user_inst: str, db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> str:
        schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = rp.deleteKnowledgeLLMPrompt(subquery, downstream_subqueries, full_sql, user_inst, schema_str)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        refined_sql: str = ""
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            refined_sql = rp.MDKnowledgeLLMResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.deleteKnowledgeLLM: {e}\n{traceback.format_exc()}")
            refined_sql = ""
        finally:
            return refined_sql
        
    def addKnowledgeLLM(self, subquery: dt.StructuredNode, downstream_subqueries: List[dt.StructuredNode], full_sql: str, user_inst: str, db_descrips: List[dt.TableDescrip], candidates: List[dt.SQLStmtKnow], debug_folder_path: str) -> Tuple[str, List[dt.FRQueryLLMResp]]:
        schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = rp.addKnowledgeLLMPrompt(subquery, downstream_subqueries, full_sql, user_inst, schema_str, candidates)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        refined_sql: str = ""
        filtered_candidates: List[dt.FRQueryLLMResp] = []
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            refined_sql, filtered_candidates = rp.addKnowledgeLLMResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.addKnowledgeLLM: {e}\n{traceback.format_exc()}")
            refined_sql = ""
            filtered_candidates = []
        finally:
            return refined_sql, filtered_candidates
        
    def fixGrammarLLM(self, sql_with_error: List[dt.SQLAndErr], db_descrips: List[dt.TableDescrip], debug_folder_path: str) -> str:
        schema_str = extNLKnow.schemasENK(db_descrips)
        prompt = cnl2s.fixGrammarLLMPrompt(sql_with_error, schema_str)
        debugInfo2File(f'=====Prompt=====\n{prompt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
        refined_sql: str = ""
        try:
            response = self.llm_instance.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                stream=False,
                response_format={
                    'type': 'json_object'
                }
            )
            txt = response.choices[0].message.content
            debugInfo2File(f'=====Response=====\n{txt}\n\n', Path(debug_folder_path, 'prompt&Resp.txt'))
            refined_sql = rp.MDKnowledgeLLMResp(txt)
        except Exception as e:
            debugger.error(f"Error in LLMClient.fixGrammarLLM: {e}\n{traceback.format_exc()}")
            refined_sql = ""
        finally:
            return refined_sql

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    client = LLMClient('qw')
    client.printAvailableModels()