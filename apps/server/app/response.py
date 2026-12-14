"""统一响应结构：成功、失败与分页都从这里生成。

分层位置：基础设施层，被 api 与 errors 使用。
依赖方向：只依赖 Flask 的 jsonify，不导入业务模块。
关键约定：
- 成功：{code: 0, message: "ok", data}；
- 失败：{code: 非 0, message, data, errors?}，HTTP 状态码与 code 一致；
- 分页 data：{list, page, page_size, total}。
"""

from __future__ import annotations

from typing import Any

from flask import jsonify


def ok(data: Any = None, message: str = "ok"):
    """成功响应，固定 code=0；data 原样放进 data 字段。"""
    return jsonify({"code": 0, "message": message, "data": data})


def fail(
    code: int,
    message: str,
    data: Any = None,
    errors: list[dict] | None = None,
):
    """失败响应，返回 (jsonify 响应, HTTP 状态码)。

    errors 只在字段级校验时出现，形如 [{"field": ..., "message": ...}]。
    """
    payload: dict[str, Any] = {"code": code, "message": message, "data": data}
    if errors:
        payload["errors"] = errors
    return jsonify(payload), code


def page_data(items: list[dict], page: int, page_size: int, total: int) -> dict:
    """拼分页 data；total 统一转 int，避免驱动返回 Decimal 之类前端不认识的值。"""
    return {
        "list": items,
        "page": page,
        "page_size": page_size,
        "total": int(total),
    }
