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
