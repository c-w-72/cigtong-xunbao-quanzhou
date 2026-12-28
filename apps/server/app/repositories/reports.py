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
        "expires_at": fmt_time(row.get("expires_at")),
        "revoked": bool(row.get("revoked") or 0),
        "expired": bool(row.get("expired") or 0),
        "view_count": int(row.get("view_count") or 0),
        "last_view_time": fmt_time(row.get("last_view_time")),
        "create_time": fmt_time(row["create_time"]),
        "update_time": fmt_time(row["update_time"]),
    }


SHARE_SELECT = (
    "SELECT id, token, scope, owner_id, title, group_name, created_by, payload_json, "
    "       expires_at, revoked, view_count, last_view_time, "
    "       (expires_at IS NOT NULL AND expires_at < NOW()) AS expired, "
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
    expires_at: str | None = None,
) -> int:
    return insert(
        "INSERT INTO study_share "
        "(token, scope, owner_id, title, group_name, created_by, payload_json, expires_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            token,
            scope,
            owner_id,
            title[:120],
            group_name[:100],
            created_by[:50],
            json.dumps(payload, ensure_ascii=False),
            expires_at,
        ),
    )


def update_snapshot(
    share_id: int,
    *,
    title: str,
    group_name: str,
    created_by: str,
    payload: dict[str, Any],
    expires_at: str | None = None,
    token: str | None = None,
    reset_views: bool = False,
) -> int:
    """更新快照内容但保留原 token；撤回后重新分享时 reset_views=True 并换新 token。"""
    sets = (
        "title = %s, group_name = %s, created_by = %s, payload_json = %s, "
        "expires_at = %s, revoked = 0, update_time = NOW()"
    )
    params: list[Any] = [
        title[:120],
        group_name[:100],
        created_by[:50],
        json.dumps(payload, ensure_ascii=False),
        expires_at,
    ]
    if token is not None:
        sets += ", token = %s"
        params.append(token)
    if reset_views:
        sets += ", view_count = 0, last_view_time = NULL"
    params.append(share_id)
    return execute(
        f"UPDATE study_share SET {sets} WHERE id = %s",
        params,
    )


def revoke(share_id: int) -> int:
    return execute(
        "UPDATE study_share SET revoked = 1, update_time = NOW() WHERE id = %s", (share_id,)
    )


def increment_view(share_id: int) -> int:
    """只对仍有效且未撤回的链接累计；返回受影响行数，0 表示链接已失效。"""
    return execute(
        "UPDATE study_share SET view_count = view_count + 1, last_view_time = NOW() "
        "WHERE id = %s AND revoked = 0 AND (expires_at IS NULL OR expires_at >= NOW())",
        (share_id,),
    )


# ---------------------------------------------------------------------------
# AI 报告反馈（study_report_feedback）
# ---------------------------------------------------------------------------


def add_feedback(
    *,
    scope: str,
    owner_id: int,
    helpful: bool,
    reason: str,
    created_by: str,
) -> int:
    return insert(
        "INSERT INTO study_report_feedback (scope, owner_id, helpful, reason, created_by) "
        "VALUES (%s,%s,%s,%s,%s)",
        (scope, owner_id, 1 if helpful else 0, reason[:300], created_by[:50]),
    )


def feedback_summary(scope: str, owner_id: int) -> dict:
    row = fetch_one(
        "SELECT COUNT(*) AS total, COALESCE(SUM(helpful),0) AS helpful FROM study_report_feedback "
        "WHERE scope = %s AND owner_id = %s",
        (scope, owner_id),
    ) or {}
    return {
        "total": int(row.get("total") or 0),
        "helpful": int(row.get("helpful") or 0),
        "helpful_rate": round(int(row.get("helpful") or 0) / int(row.get("total") or 1) * 100),
    }
