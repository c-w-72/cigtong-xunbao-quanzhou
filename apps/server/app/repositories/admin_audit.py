"""管理员写操作审计（admin_audit_log）：由 admin_required 自动记录成功请求。"""

from __future__ import annotations

from typing import Any

from ..db import fetch_all, fetch_value, insert
from ..utils import fmt_time


def record(*, admin_id: int, admin_name: str, action: str, path: str, status_code: int) -> None:
    insert(
        "INSERT INTO admin_audit_log (admin_id, admin_name, action, path, status_code) "
        "VALUES (%s,%s,%s,%s,%s)",
        (admin_id, admin_name[:50], action[:16], path[:255], int(status_code)),
    )


def list_logs(
    page: int, page_size: int, *, keyword: str = "", admin_id: int | None = None
) -> tuple[list[dict], int]:
    where = ["1 = 1"]
    params: list[Any] = []
    if keyword:
        like = f"%{keyword}%"
        where.append("(admin_name LIKE %s OR path LIKE %s OR action LIKE %s)")
        params.extend([like, like, like])
    if admin_id is not None:
        where.append("admin_id = %s")
        params.append(admin_id)
    clause = " AND ".join(where)
    total = int(fetch_value(f"SELECT COUNT(*) AS c FROM admin_audit_log WHERE {clause}", params, 0) or 0)
    if total == 0:
        return [], 0
    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT id, admin_id, admin_name, action, path, status_code, create_time "
        f"FROM admin_audit_log WHERE {clause} ORDER BY id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [
        {
            "id": int(row["id"]),
            "admin_id": int(row["admin_id"]),
            "admin_name": row["admin_name"],
            "action": row["action"],
            "path": row["path"],
            "status_code": int(row["status_code"]),
            "create_time": fmt_time(row["create_time"]),
        }
        for row in rows
    ], total
