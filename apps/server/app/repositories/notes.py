"""观察笔记互动（v1.8）：点赞、评论、教师点评与优秀作品墙。"""

from __future__ import annotations

from typing import Any

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time

NOTE_SELECT = (
    "SELECT c.id, c.user_id, u.nickname, c.spot_id, s.name AS spot_name, c.note, c.photo, "
    "       c.checkin_time, c.featured, c.featured_by, c.featured_time "
    "FROM checkin c JOIN `user` u ON u.id = c.user_id JOIN scenic_spot s ON s.id = c.spot_id "
    "WHERE c.note <> '' "
)


def _note_row(row: dict) -> dict:
    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "nickname": row["nickname"],
        "spot_id": int(row["spot_id"]),
        "spot_name": row["spot_name"],
        "note": row["note"],
        "photo": row.get("photo") or "",
        "checkin_time": fmt_time(row["checkin_time"]),
        "featured": bool(row.get("featured")),
        "featured_by": row.get("featured_by") or "",
        "featured_time": fmt_time(row.get("featured_time")),
    }


def _enrich(rows: list[dict], viewer_id: int | None = None) -> list[dict]:
    if not rows:
        return []
    ids = [int(row["id"]) for row in rows]
    placeholders = ",".join(["%s"] * len(ids))
    feedback = fetch_all(
        "SELECT checkin_id, author_type, author_id, author_name, kind, content, create_time "
        f"FROM note_feedback WHERE checkin_id IN ({placeholders}) ORDER BY id ASC",
        ids,
    )
    likes: dict[int, int] = {}
    liked_by_me: set[int] = set()
    comments: dict[int, list[dict]] = {}
    for item in feedback:
        note_id = int(item["checkin_id"])
        if item["kind"] == "like":
            likes[note_id] = likes.get(note_id, 0) + 1
            if viewer_id is not None and item["author_type"] == "student" and int(item["author_id"]) == viewer_id:
                liked_by_me.add(note_id)
        elif item["kind"] == "comment":
            comments.setdefault(note_id, []).append(
                {
                    "author_type": item["author_type"],
                    "author_name": item["author_name"],
                    "content": item["content"],
                    "create_time": fmt_time(item["create_time"]),
                }
            )
    result = []
    for row in rows:
        note_id = int(row["id"])
        item = _note_row(row)
        item["like_count"] = likes.get(note_id, 0)
        item["liked_by_me"] = note_id in liked_by_me
        item["comments"] = comments.get(note_id, [])
        item["comment_count"] = len(item["comments"])
        result.append(item)
    return result


def wall(page: int, page_size: int, viewer_id: int | None = None) -> tuple[list[dict], int]:
    total = int(fetch_value("SELECT COUNT(*) AS c FROM checkin WHERE note <> ''", (), 0) or 0)
    if total == 0:
        return [], 0
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"{NOTE_SELECT} ORDER BY c.featured DESC, c.checkin_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [page_size, offset],
    )
    return _enrich(rows, viewer_id), total


def admin_list(page: int, page_size: int, *, keyword: str = "") -> tuple[list[dict], int]:
    where = ["c.note <> ''"]
    params: list[Any] = []
    if keyword:
        like = f"%{keyword}%"
        where.append("(c.note LIKE %s OR u.nickname LIKE %s OR s.name LIKE %s)")
        params.extend([like, like, like])
    clause = " AND ".join(where)
    total = int(
        fetch_value(
            "SELECT COUNT(*) AS c FROM checkin c JOIN `user` u ON u.id = c.user_id "
            "JOIN scenic_spot s ON s.id = c.spot_id WHERE " + clause,
            params,
            0,
        )
        or 0
    )
    if total == 0:
        return [], 0
    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT c.id, c.user_id, u.nickname, c.spot_id, s.name AS spot_name, c.note, c.photo, "
        "       c.checkin_time, c.featured, c.featured_by, c.featured_time "
        "FROM checkin c JOIN `user` u ON u.id = c.user_id JOIN scenic_spot s ON s.id = c.spot_id "
        f"WHERE {clause} ORDER BY c.featured DESC, c.checkin_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return _enrich(rows), total


def get_note(checkin_id: int) -> dict | None:
    row = fetch_one(f"{NOTE_SELECT} AND c.id = %s", (checkin_id,))
    return _note_row(row) if row else None


def add_like(checkin_id: int, user_id: int, author_name: str) -> None:
    exists = fetch_value(
        "SELECT 1 FROM note_feedback WHERE checkin_id = %s AND author_type = 'student' "
        "AND author_id = %s AND kind = 'like' LIMIT 1",
        (checkin_id, user_id),
    )
    if not exists:
        insert(
            "INSERT INTO note_feedback (checkin_id, author_type, author_id, author_name, kind) "
            "VALUES (%s,'student',%s,%s,'like')",
            (checkin_id, user_id, author_name[:50]),
        )


def remove_like(checkin_id: int, user_id: int) -> int:
    return execute(
        "DELETE FROM note_feedback WHERE checkin_id = %s AND author_type = 'student' "
        "AND author_id = %s AND kind = 'like'",
        (checkin_id, user_id),
    )


def like_count(checkin_id: int) -> int:
    return int(
        fetch_value(
            "SELECT COUNT(*) AS c FROM note_feedback WHERE checkin_id = %s AND kind = 'like'",
            (checkin_id,),
            0,
        )
        or 0
    )


def add_comment(
    checkin_id: int, *, author_type: str, author_id: int, author_name: str, content: str
) -> dict:
    comment_id = insert(
        "INSERT INTO note_feedback (checkin_id, author_type, author_id, author_name, kind, content) "
        "VALUES (%s,%s,%s,%s,'comment',%s)",
        (checkin_id, author_type, author_id, author_name[:50], content[:300]),
    )
    row = fetch_one(
        "SELECT author_type, author_name, content, create_time FROM note_feedback WHERE id = %s",
        (comment_id,),
    )
    return {
        "id": comment_id,
        "author_type": row["author_type"],
        "author_name": row["author_name"],
        "content": row["content"],
        "create_time": fmt_time(row["create_time"]),
    }


def set_featured(checkin_id: int, featured: bool, admin_name: str) -> None:
    if featured:
        execute(
            "UPDATE checkin SET featured = 1, featured_by = %s, featured_time = NOW() WHERE id = %s",
            (admin_name[:50], checkin_id),
        )
    else:
        execute(
            "UPDATE checkin SET featured = 0, featured_by = '', featured_time = NULL WHERE id = %s",
            (checkin_id,),
        )


def featured_count() -> int:
    return int(fetch_value("SELECT COUNT(*) AS c FROM checkin WHERE featured = 1", (), 0) or 0)
