"""CSV 导出工具：UTF-8 BOM、公式注入转义与下载响应。

分层位置：基础设施层，被 api/admin_checkins 调用。
依赖方向：只依赖标准库 csv / io 与 Flask 的 Response。
关键约束：
1. 开头必须写 `\ufeff`，否则 Excel 用 GBK 打开会把中文显示成乱码；
2. 单元格以 `= + - @` 开头时前置单引号，避免 Excel 当成公式执行（CSV 注入）；
3. 文件名用 ASCII，中文文件名交给前端 `downloadResponse` 处理更稳。
"""

from __future__ import annotations

import csv
import io
from typing import Any

from flask import Response

DANGEROUS_PREFIXES = ("=", "+", "-", "@")


def csv_safe(value: Any) -> str:
    """把单元格转成字符串并转义公式注入；None 输出空串。"""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(DANGEROUS_PREFIXES) else text


def build_csv_response(headers: list[str], rows: list[list[Any]], filename: str) -> Response:
    """拼装带 BOM 的 CSV 下载响应。"""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([csv_safe(cell) for cell in row])

    return Response(
        buffer.getvalue().encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            # 前端 axios/uni.request 读它来提示导出条数
            "X-Row-Count": str(len(rows)),
        },
    )
