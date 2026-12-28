"""教师任务模板（task_template）：v1.7 起从浏览器 localStorage 上云，跨设备可复用。"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, insert
from ..utils import fmt_time


def _row(row: dict) -> dict:
    raw_ids = str(row.get("spot_ids") or "").split(",")
    return {
        "id": int(row["id"]),
        "name": row["name"],
        "title": row["title"],
        "group_name": row["group_name"],
        "template": row["route_key"],
        "spot_ids": [int(piece) for piece in raw_ids if piece.strip().isdigit()],
        "deadline": row["deadline"] or "",
        "created_by": row.get("created_by") or "",
        "create_time": fmt_time(row.get("create_time")),
    }


def list_all(limit: int = 50) -> list[dict]:
    rows = fetch_all(
        "SELECT id, name, title, group_name, route_key, spot_ids, deadline, created_by, create_time "
        "FROM task_template ORDER BY id DESC LIMIT %s",
        (max(1, min(100, int(limit))),),
    )
    return [_row(row) for row in rows]


def get(template_id: int) -> dict | None:
    row = fetch_one(
        "SELECT id, name, title, group_name, route_key, spot_ids, deadline, created_by, create_time "
        "FROM task_template WHERE id = %s",
        (template_id,),
    )
    return _row(row) if row else None


def create(
    *,
    name: str,
    title: str,
    group_name: str,
    template: str,
    spot_ids: list[int],
    deadline: str,
    created_by: str,
) -> int:
    return insert(
        "INSERT INTO task_template "
        "(name, title, group_name, route_key, spot_ids, deadline, created_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (
            name[:50],
            title[:100],
            group_name[:50],
            template[:20],
            ",".join(str(i) for i in spot_ids),
            deadline[:32],
            created_by[:50],
        ),
    )


def delete(template_id: int) -> int:
    return execute("DELETE FROM task_template WHERE id = %s", (template_id,))
