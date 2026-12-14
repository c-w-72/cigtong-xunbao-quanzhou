"""迁移 SQL 拆分工具。

为什么不用 sql.split(";")：分号可能出现在字符串或注释里，硬拆会把一条语句截断。
本模块按字符扫描，跳过单引号、双引号、行注释和块注释后再按分号切分。
分层位置：scripts 内部工具，被 migrate.py 使用。
依赖方向：只依赖标准库，不导入 app。
"""

from __future__ import annotations


def split_sql(sql: str) -> list[str]:
    """把一份 SQL 文件拆成可逐条执行的语句列表。

    字符串与注释里的分号会被忽略；空语句丢弃；末尾没有分号的语句也会保留。
    """
    statements: list[str] = []
    buffer: list[str] = []
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    index = 0
    length = len(sql)

    while index < length:
        char = sql[index]
        next_char = sql[index + 1] if index + 1 < length else ""

        if in_line_comment:
            if char == "\n":
                in_line_comment = False
            index += 1
            continue
        if in_block_comment:
            if char == "*" and next_char == "/":
                in_block_comment = False
                index += 2
                continue
            index += 1
            continue
        if in_single:
            buffer.append(char)
            # MySQL 默认允许反斜杠转义，跳过后才不会把 \' 当成字符串结束
            if char == "\\" and next_char:
                buffer.append(next_char)
                index += 2
                continue
            if char == "'":
                in_single = False
            index += 1
            continue
        if in_double:
            buffer.append(char)
            if char == "\\" and next_char:
                buffer.append(next_char)
                index += 2
                continue
            if char == '"':
                in_double = False
            index += 1
            continue

        # "--" 后必须跟空白或到行尾才算注释，避免把 a--b 这类表达式误判
        if char == "-" and next_char == "-" and (
            index + 2 >= length or sql[index + 2].isspace()
        ):
            in_line_comment = True
            index += 2
            continue
        if char == "/" and next_char == "*":
            in_block_comment = True
            index += 2
            continue
        if char == "'":
            in_single = True
            buffer.append(char)
            index += 1
            continue
        if char == '"':
            in_double = True
            buffer.append(char)
            index += 1
            continue
        if char == ";":
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
            index += 1
            continue
        buffer.append(char)
        index += 1

    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements
