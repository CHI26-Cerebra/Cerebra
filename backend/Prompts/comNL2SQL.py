"""Common NL2SQL prompts used in the project."""

import json
import copy
from typing import Dict, List, Literal, Optional, Union, TypedDict, Tuple
from typeguard import typechecked

import Auxiliary.dataType as dt
import Auxiliary.constant as const
from debugger import debugger


@typechecked
def fixGrammarLLMPrompt(sql_with_error: List[dt.SQLAndErr], schema_str: str) -> str:
	initial: dt.SQLAndErr = sql_with_error[0]
	following: List[dt.SQLAndErr] = sql_with_error[1:]

	inst = f"""You are an expert in SQLite. You are given the **{const.PH_SCHEMAS}** of the database you are working with, the **Initial SQL scripts and Errors**, and the **Following modified SQL scripts and Errors (if available)**. Your task is to fix the grammar errors in the **Initial SQL scripts** based on the (multiple) error messages provided. You should try to make minimum changes to the original SQL scripts while ensuring that the modified SQL scripts are grammatically correct and can be executed without errors. Output in JSON format."""

	json_format = """```json
{
	"result_sql": <String. The corrected SQL script.>
}
```"""
	initial_part = f"""## Initial SQL scripts and Errors

The initial SQL scripts is:

```sql
{initial['sql']}
```

The error message you received is:

```
{initial['error']}
```"""
	following_part = """## Following modified SQL scripts and Errors (if available)"""
	if len(following) == 0:
		following_part += "\n\nNo following modified SQL scripts and Errors are available."
	else:
		for i, item in enumerate(following):
			following_part += f"""\n\nThe following modified SQL scripts {i+1} is:
```sql
{item['sql']}
```

The error message you received is:

```
{item['error']}
```"""

	prompt = f"""{inst}\n\n{json_format}\n\n{schema_str}\n\n{initial_part}\n\n{following_part}\n\n## Your Output"""
	return prompt