"""研学报告公开分享快照（study_share）数据访问（v1.6）。

分层位置：repository 层，只拼 SQL 与整理字段；不生成报告、不判断 HTTP 状态码。
关键约束：payload_json 只存脱敏后的报告事实（昵称/点位/统计），绝不写入设备号或密钥。
"""

from __future__ import annotations

import json
from typing import Any

from ..db import execute, fetch_one, insert
from ..utils import fmt_time


def _share_row(row: dict) -> dict:
    try:
        payload = json.loads(row["payload_json"] or "{}")
    except (TypeError, ValueError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    return {
        "id": int(row["id"]),
        "token": row["token"],
        "scope": row["scope"],
        "owner_id": int(row["owner_id"]),
        "title": row["title"],
        "group_name": row.get("group_name") or "",
        "created_by": row.get("created_by") or "",
        "payload": payload,
        "create_time": fmt_time(row["create_time"]),
        "update_time": fmt_time(row["update_time"]),
    }


SHARE_SELECT = (
    "SELECT id, token, scope, owner_id, title, group_name, created_by, payload_json, "
    "       create_time, update_time FROM study_share "
)


def get_by_token(token: str) -> dict | None:
    row = fetch_one(f"{SHARE_SELECT}WHERE token = %s", (token,))
    return _share_row(row) if row else None


def get_by_owner(scope: str, owner_id: int) -> dict | None:
    row = fetch_one(f"{SHARE_SELECT}WHERE scope = %s AND owner_id = %s", (scope, owner_id))
    return _share_row(row) if row else None


def create_snapshot(
    *,
    token: str,
    scope: str,
    owner_id: int,
    title: str,
    group_name: str,
    created_by: str,
    payload: dict[str, Any],
) -> int:
    return insert(
        "INSERT INTO study_share "
        "(token, scope, owner_id, title, group_name, created_by, payload_json) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (
            token,
            scope,
            owner_id,
            title[:120],
            group_name[:100],
            created_by[:50],
            json.dumps(payload, ensure_ascii=False),
        ),
    )


def update_snapshot(
    share_id: int,
    *,
    title: str,
    group_name: str,
    created_by: str,
    payload: dict[str, Any],
) -> int:
    """更新快照内容但保留原 token，已发出去的链接仍可打开新快照。"""
    return execute(
        "UPDATE study_share SET title = %s, group_name = %s, created_by = %s, payload_json = %s "
        "WHERE id = %s",
        (
            title[:120],
            group_name[:100],
            created_by[:50],
            json.dumps(payload, ensure_ascii=False),
            share_id,
        ),
    )
