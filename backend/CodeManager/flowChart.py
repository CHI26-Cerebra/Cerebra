from sqlglot import tokenize, TokenType
from typing import Optional, Tuple, List, Dict, Any, Literal, Set
from typeguard import typechecked

from debugger import debugger



@typechecked
def normalizeSQL4Matching(sql_text: str) -> str:
    """Although it will throw quotes, e.g. WHERE label = '-' --> WHERE label = -, but never mind"""
    tokens = list(tokenize(sql_text, read="sqlite"))
    normalized_tokens = []
    
    for token in tokens:
        if token.token_type not in [TokenType.SPACE, TokenType.BREAK]:
            normalized_tokens.append(token.text)
    
    return ' '.join(normalized_tokens)

@typechecked
def findSQLSubstringPositions(sql_script: str, sql_substring: str) -> Optional[Tuple[int, int]]:
    # 标准化两个SQL字符串
    normalized_script = normalizeSQL4Matching(sql_script)
    normalized_substring = normalizeSQL4Matching(sql_substring)

    # 在标准化的字符串中找到匹配位置
    normalized_start = normalized_script.find(normalized_substring)
    if normalized_start == -1:
        return None
    
    # 将标准化位置映射回原始字符串
    script_tokens = list(tokenize(sql_script, read="sqlite"))
    substring_tokens = list(tokenize(sql_substring, read="sqlite"))

    # 计算需要匹配的token数量
    target_token_count = len([t for t in substring_tokens if t.token_type not in [TokenType.SPACE, TokenType.BREAK]])
    
    matched_tokens = 0
    start_pos = None
    end_pos = None
    
    for i, token in enumerate(script_tokens):
        if token.token_type not in [TokenType.SPACE, TokenType.BREAK]:
            if matched_tokens == 0:
                # 检查是否开始匹配
                remaining_tokens = [t for t in script_tokens[i:] if t.token_type not in [TokenType.SPACE, TokenType.BREAK]]
                if len(remaining_tokens) >= target_token_count:
                    # 检查token序列是否匹配
                    match = True
                    for j, sub_token in enumerate([t for t in substring_tokens if t.token_type not in [TokenType.SPACE, TokenType.BREAK]]):
                        if j >= len(remaining_tokens) or remaining_tokens[j].text != sub_token.text:
                            match = False
                            break
                    
                    if match:
                        start_pos = token.start
                        matched_tokens = 1
            else:
                matched_tokens += 1
                
            if matched_tokens == target_token_count:
                end_pos = token.end
                break
    
    return (start_pos, end_pos) if start_pos is not None and end_pos is not None else None


# @TODO: maybe this one will be better?
@typechecked  
def findSQLSubstringPositions_new(sql_script: str, sql_substring: str) -> Optional[Tuple[int, int]]:
    # 直接基于token匹配，不需要先做字符串查找
    script_tokens = list(tokenize(sql_script, read="sqlite"))
    substring_tokens = list(tokenize(sql_substring, read="sqlite"))

    # 过滤掉空格和换行的tokens
    script_meaningful_tokens = [t for t in script_tokens if t.token_type not in [TokenType.SPACE, TokenType.BREAK]]
    substring_meaningful_tokens = [t for t in substring_tokens if t.token_type not in [TokenType.SPACE, TokenType.BREAK]]
    
    
    if not substring_meaningful_tokens:
        return None
        
    # 在meaningful tokens中查找匹配序列
    for i in range(len(script_meaningful_tokens) - len(substring_meaningful_tokens) + 1):
        match = True
        for j in range(len(substring_meaningful_tokens)):
            if script_meaningful_tokens[i + j].text != substring_meaningful_tokens[j].text:
                match = False
                break
        
        if match:
            # 找到原始token在完整token列表中的位置
            start_token = script_meaningful_tokens[i]
            end_token = script_meaningful_tokens[i + len(substring_meaningful_tokens) - 1]
            return (start_token.start, end_token.end)
    
    return None


@typechecked
def findAllSQLSubstringPositions(sql_script: str, sql_substring: str) -> List[Tuple[int, int]]:
    """
    找到所有匹配的 SQL 子字符串位置
    
    Args:
        sql_script (str): 完整的 SQL 脚本
        sql_substring (str): 要查找的 SQL 子字符串
        
    Returns:
        List[Tuple[int, int]]: 所有匹配位置的列表，每个位置是一个 (start, end) 元组
    """
    # 直接基于token匹配，不需要先做字符串查找
    script_tokens = list(tokenize(sql_script, read="sqlite"))
    substring_tokens = list(tokenize(sql_substring, read="sqlite"))

    # 过滤掉空格和换行的tokens
    script_meaningful_tokens = [t for t in script_tokens if t.token_type not in [TokenType.SPACE, TokenType.BREAK]]
    substring_meaningful_tokens = [t for t in substring_tokens if t.token_type not in [TokenType.SPACE, TokenType.BREAK]]
    
    if not substring_meaningful_tokens:
        return []
        
    positions = []
    
    # 在meaningful tokens中查找所有匹配序列
    for i in range(len(script_meaningful_tokens) - len(substring_meaningful_tokens) + 1):
        match = True
        for j in range(len(substring_meaningful_tokens)):
            if script_meaningful_tokens[i + j].text != substring_meaningful_tokens[j].text:
                match = False
                break
        
        if match:
            # 找到原始token在完整token列表中的位置
            start_token = script_meaningful_tokens[i]
            end_token = script_meaningful_tokens[i + len(substring_meaningful_tokens) - 1]
            positions.append((start_token.start, end_token.end))
    
    return positions

@typechecked
def processAnnotationsWithSQL(annotations: List[Dict[str, Any]], sql_script: str) -> List[Dict[str, Any]]:
    """
    为 annotations 添加在指定 SQL 中的位置信息
    
    Args:
        annotations (List[Dict[str, Any]]): 注解列表
        sql_script (str): SQL 脚本
        
    Returns:
        List[Dict[str, Any]]: 带有位置信息的注解列表
    """
    # 先对annotations进行去重，去掉sql_substring相同的annotation
    unique_annotations = []
    seen_substrings = set()
    
    for annotation in annotations:
        sql_substring = annotation.get("sql_substring", "")
        if sql_substring and sql_substring not in seen_substrings:
            seen_substrings.add(sql_substring)
            unique_annotations.append(annotation)
    
    processed_annotations = []
    
    for annotation in unique_annotations:
        sql_substring = annotation.get("sql_substring", "")
        if sql_substring:
            # 找到所有匹配位置
            positions = findAllSQLSubstringPositions(sql_script, sql_substring)
            
            if positions:
                # 为每个位置创建一个 annotation 副本
                for i, (start, end) in enumerate(positions):
                    annotation_copy = annotation.copy()
                    annotation_copy['positions'] = {
                        'start': start,
                        'end': end
                    }
                    processed_annotations.append(annotation_copy)
    
    return processed_annotations