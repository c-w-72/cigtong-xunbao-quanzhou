"""AI 问答记录（chat_log 表）。

分层位置：repository 层；api/ai 与 api/admin_ai_logs 调用。
依赖方向：repositories → db / utils / users.mask_device。
关键约束：
- 无论成功、客户端断开还是上游故障都要落库，故障时 answer 可能为空、error_msg 有值；
- 管理端列表要能按 spot_id / is_bad / keyword 过滤，详情含 provider、model 与 error_msg；
- 绝不在 error_msg 里存密钥，写入前由 ai.sanitize_error 处理。
"""

from __future__ import annotations

from typing import Any

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time
from .users import mask_device

LOG_COLUMNS = (
    "id, user_id, spot_id, conversation_id, question, answer, provider, model, "
    "is_bad, error_msg, create_time"
)


def create_log(
    *,
    user_id: int,
    spot_id: int | None,
    conversation_id: str,
    question: str,
    answer: str,
    provider: str,
    model: str,
    error_msg: str = "",
) -> int:
    """写一条问答记录，返回自增 id；流式结束、断开、故障三条路径都复用它。"""
    return insert(
        "INSERT INTO chat_log "
        "(user_id, spot_id, conversation_id, question, answer, provider, model, is_bad, error_msg) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,0,%s)",
        (user_id, spot_id, conversation_id, question, answer, provider, model, error_msg),
    )


def _list_row(row: dict) -> dict:
    """列表结构：截断答案预览，避免一页几十条长文本把响应撑大。"""
    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "nickname": row["nickname"],
        "device_id": mask_device(row["device_id"]),
        "spot_id": int(row["spot_id"]) if row["spot_id"] is not None else None,
        "spot_name": row["spot_name"],
        "conversation_id": row["conversation_id"],
        "question": row["question"],
        "answer_preview": (row["answer"] or "")[:120],
        "provider": row["provider"],
        "model": row["model"],
        "is_bad": int(row["is_bad"]),
        "has_error": bool(row["error_msg"]),
        "create_time": fmt_time(row["create_time"]),
    }


ADMIN_SELECT = (
    "SELECT c.id, c.user_id, u.nickname, u.device_id, c.spot_id, s.name AS spot_name, "
    "       c.conversation_id, c.question, c.answer, c.provider, c.model, c.is_bad, "
    "       c.error_msg, c.create_time "
    "FROM chat_log c JOIN `user` u ON u.id = c.user_id "
    "LEFT JOIN scenic_spot s ON s.id = c.spot_id "
)


def _filters(
    *, spot_id: int | None = None, is_bad: int | None = None, keyword: str = ""
) -> tuple[str, list[Any]]:
    """列表与计数共用条件，保证 total 与 list 一致。"""
    where = ["1 = 1"]
    params: list[Any] = []
    if spot_id is not None:
        where.append("c.spot_id = %s")
        params.append(spot_id)
    if is_bad is not None:
        where.append("c.is_bad = %s")
        params.append(is_bad)
    if keyword:
        like = f"%{keyword}%"
        where.append("(c.question LIKE %s OR c.answer LIKE %s)")
        params.extend([like, like])
    return " AND ".join(where), params


def list_admin(
    page: int,
    page_size: int,
    *,
    spot_id: int | None = None,
    is_bad: int | None = None,
    keyword: str = "",
) -> tuple[list[dict], int]:
    """管理端问答记录分页，时间倒序。"""
    clause, params = _filters(spot_id=spot_id, is_bad=is_bad, keyword=keyword)
    total = int(fetch_value(f"SELECT COUNT(*) AS c FROM chat_log c WHERE {clause}", params, 0) or 0)
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    rows = fetch_all(
        f"{ADMIN_SELECT} WHERE {clause} ORDER BY c.create_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_list_row(row) for row in rows], total


def get_detail(log_id: int) -> dict | None:
    """详情：完整答案 + provider / model / error_msg，供教师判断回答质量。"""
    row = fetch_one(f"{ADMIN_SELECT} WHERE c.id = %s", (log_id,))
    if not row:
        return None
    item = _list_row(row)
    item["answer"] = row["answer"]
    item["error_msg"] = row["error_msg"]
    return item


def set_bad(log_id: int, is_bad: int) -> int:
    """标/取消差评，返回受影响行数。"""
    return execute("UPDATE chat_log SET is_bad = %s WHERE id = %s", (is_bad, log_id))


def exists(log_id: int) -> bool:
    """判断记录是否存在，标差评前用它给 404。"""
    return bool(fetch_value("SELECT 1 FROM chat_log WHERE id = %s", (log_id,)))


# ---------------------------------------------------------------------------
# 学生会话历史（v1.5）：复用既有 chat_log.conversation_id 分组，不新增表
# ---------------------------------------------------------------------------


def list_sessions(user_id: int, page: int = 1, page_size: int = 20) -> tuple[list[dict], int]:
    """按 conversation_id 汇总本设备的会话（标题取第一问，时间倒序）。

    只查当前 user_id 的记录，天然隔离其他设备的会话；没有记录的调用方给 404。
    固定最多 4 条查询：COUNT、分组聚合（含最近非空点位/是否有错误）、
    首问详情批量 IN、点位名批量 IN；会话数再多也不会逐会话 N+1。
    """
    total = int(
        fetch_value(
            "SELECT COUNT(DISTINCT conversation_id) AS c FROM chat_log WHERE user_id = %s",
            (user_id,),
            0,
        )
        or 0
    )
    if total == 0:
        return [], 0
    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT c.conversation_id, COUNT(*) AS turns, MIN(c.id) AS first_id, "
        "       MAX(c.id) AS last_id, MAX(c.create_time) AS last_time, "
        "       MAX(CASE WHEN c.error_msg <> '' THEN 1 ELSE 0 END) AS has_error, "
        "       (SELECT c2.spot_id FROM chat_log c2 "
        "         WHERE c2.user_id = %s AND c2.conversation_id = c.conversation_id "
        "           AND c2.spot_id IS NOT NULL ORDER BY c2.id DESC LIMIT 1) AS spot_id "
        "FROM chat_log c WHERE c.user_id = %s "
        "GROUP BY c.conversation_id ORDER BY last_time DESC, last_id DESC LIMIT %s OFFSET %s",
        (user_id, user_id, page_size, offset),
    )
    if not rows:
        return [], 0

    first_ids = [int(row["first_id"]) for row in rows]
    placeholders = ",".join(["%s"] * len(first_ids))
    first_rows = fetch_all(
        "SELECT id, question, provider, model, create_time FROM chat_log "
        f"WHERE id IN ({placeholders})",
        first_ids,
    )
    first_by_id = {int(row["id"]): row for row in first_rows}

    spot_ids = sorted({int(row["spot_id"]) for row in rows if row["spot_id"] is not None})
    spot_names: dict[int, str] = {}
    if spot_ids:
        placeholders = ",".join(["%s"] * len(spot_ids))
        for spot in fetch_all(
            f"SELECT id, name FROM scenic_spot WHERE id IN ({placeholders})", spot_ids
        ):
            spot_names[int(spot["id"])] = spot["name"]

    items: list[dict] = []
    for row in rows:
        first = first_by_id.get(int(row["first_id"])) or {}
        title = str(first.get("question") or "（空问题）").strip().replace("\n", " ")
        spot_id = int(row["spot_id"]) if row["spot_id"] is not None else None
        items.append(
            {
                "conversation_id": row["conversation_id"],
                "title": title[:60],
                "turns": int(row["turns"]),
                "spot_id": spot_id,
                "spot_name": spot_names.get(spot_id) if spot_id is not None else None,
                "first_time": fmt_time(first["create_time"]) if first else None,
                "last_time": fmt_time(row["last_time"]),
                "provider": first.get("provider") or "",
                "model": first.get("model") or "",
                "has_error": bool(row["has_error"]),
            }
        )
    return items, total


def get_session(user_id: int, conversation_id: str) -> dict | None:
    """取某个会话的全部消息（只限当前设备）；找不到返回 None。"""
    rows = fetch_all(
        "SELECT c.id, c.spot_id, s.name AS spot_name, c.question, c.answer, c.provider, "
        "       c.model, c.is_bad, c.error_msg, c.create_time "
        "FROM chat_log c LEFT JOIN scenic_spot s ON s.id = c.spot_id "
        "WHERE c.user_id = %s AND c.conversation_id = %s ORDER BY c.id ASC",
        (user_id, conversation_id),
    )
    if not rows:
        return None
    messages = []
    spot_id = None
    spot_name = None
    for row in rows:
        if row["spot_id"] is not None:
            spot_id = int(row["spot_id"])
            spot_name = row["spot_name"]
        messages.append(
            {
                "id": int(row["id"]),
                "question": row["question"],
                "answer": row["answer"],
                "provider": row["provider"],
                "model": row["model"],
                "is_bad": int(row["is_bad"]),
                "error": bool(row["error_msg"]),
                "create_time": fmt_time(row["create_time"]),
            }
        )
    first_q = str(rows[0]["question"] or "").strip()
    return {
        "conversation_id": conversation_id,
        "title": first_q[:60],
        "turns": len(messages),
        "spot_id": spot_id,
        "spot_name": spot_name,
        "first_time": fmt_time(rows[0]["create_time"]),
        "last_time": fmt_time(rows[-1]["create_time"]),
        "messages": messages,
    }


def recent_history(user_id: int, conversation_id: str, limit: int = 4) -> list[dict]:
    """取当前会话最近 limit 轮成功的问答（按时间正序），供大模型多轮上下文使用。"""
    rows = fetch_all(
        "SELECT question, answer FROM chat_log WHERE user_id = %s AND conversation_id = %s "
        "AND error_msg = '' AND answer <> '' ORDER BY id DESC LIMIT %s",
        (user_id, conversation_id, limit),
    )
    rows.reverse()
    return [{"question": str(r["question"]), "answer": str(r["answer"])} for r in rows]
