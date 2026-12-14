"""公开接口：目前只有健康检查。

分层位置：api 层，直接调用 db 的只读查询。
依赖方向：api → db / response；不需要鉴权。
关键约束：健康检查必须自己吞掉数据库异常，否则数据库挂了时探活接口也会跟着 500。
"""

from __future__ import annotations

from flask import Blueprint

from ..db import fetch_value
from ..response import ok

public_bp = Blueprint("public", __name__)


@public_bp.get("/health")
def health():
    """探活接口 GET /api/health。

    返回：{status: ok|degraded, db: ok|error, version}。
    数据库能执行 SELECT 1 时 status=ok；否则降级为 degraded 但仍返回 HTTP 200，
    让调用方分得清“进程活着但依赖异常”和“服务没起来”。
    """
    try:
        fetch_value("SELECT 1")
        db_status = "ok"
    except Exception:  # noqa: BLE001 - 健康检查需要报告降级
        # 这里不能把异常抛出去，否则探活接口自己也 500，就看不出是哪一层坏了
        db_status = "error"
    return ok(
        {
            "status": "ok" if db_status == "ok" else "degraded",
            "db": db_status,
            "version": "starter-1.0.0",
        }
    )
