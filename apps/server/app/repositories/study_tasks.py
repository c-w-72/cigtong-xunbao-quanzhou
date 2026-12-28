"""研学小组任务（study_task / study_task_member）数据访问。

分层位置：repository 层，只拼 SQL 与整理字段，不判断 HTTP 状态码。
依赖方向：repositories → db / utils / users.mask_device。
关键约束：
- 任务进度不落冗余字段：始终用成员在任务路线点位上的 checkin 记录实时派生；
- spot_ids 以逗号分隔保存，读出时转成去重后的 int 列表，顺序即路线顺序；
- overdue 由数据库 NOW() 比较截止时间得出，避免应用服务器与数据库时区不一致。
"""

from __future__ import annotations

import json
from typing import Any

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time
from .users import mask_device


def _parse_ids(text: str | None) -> list[int]:
    """逗号分隔的 spot_ids → int 列表（保留顺序、去重）。"""
    ids: list[int] = []
    for piece in str(text or "").split(","):
        piece = piece.strip()
        if not piece:
            continue
        try:
            value = int(piece)
        except ValueError:
            continue
        if value > 0 and value not in ids:
            ids.append(value)
    return ids


def _task_row(row: dict) -> dict:
    """把 study_task 行整理成接口友好的结构。"""
    data = {
        "id": int(row["id"]),
        "title": row["title"],
        "group_name": row["group_name"],
        "class_name": row.get("class_name") or "",
        "term": row.get("term") or "",
        "spot_ids": _parse_ids(row.get("spot_ids")),
        "min_active_members": int(row.get("min_active_members") or 1),
        "join_code": row["join_code"],
        "deadline": fmt_time(row.get("deadline")),
        "status": int(row["status"]),
        "overdue": bool(row.get("overdue") or 0),
        "created_by": row.get("created_by") or "",
        "create_time": fmt_time(row.get("create_time")),
        "update_time": fmt_time(row.get("update_time")),
    }
    if row.get("join_time") is not None:
        data["join_time"] = fmt_time(row["join_time"])
    return data


TASK_SELECT = (
    "SELECT t.id, t.title, t.group_name, t.class_name, t.term, t.spot_ids, "
    "       t.min_active_members, t.join_code, t.deadline, t.status, "
    "       t.created_by, t.create_time, t.update_time, "
    "       (t.deadline IS NOT NULL AND t.deadline < NOW()) AS overdue "
    "FROM study_task t "
)


def create(
    *,
    title: str,
    group_name: str,
    spot_ids: list[int],
    join_code: str,
    deadline: str | None,
    created_by: str,
    min_active_members: int = 1,
    class_name: str = "",
    term: str = "",
) -> int:
    """新建小组任务，返回自增 id；spot_ids 按传入顺序存逗号字符串。"""
    return insert(
        "INSERT INTO study_task "
        "(title, group_name, class_name, term, spot_ids, min_active_members, join_code, deadline, status, created_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,1,%s)",
        (
            title,
            group_name,
            class_name[:50],
            term[:32],
            ",".join(str(i) for i in spot_ids),
            max(1, min(9, int(min_active_members))),
            join_code,
            deadline,
            created_by,
        ),
    )


def code_exists(code: str) -> bool:
    """邀请码是否已被占用（创建时用来保证唯一）。"""
    return bool(fetch_value("SELECT 1 FROM study_task WHERE join_code = %s", (code,)))


def update_fields(
    task_id: int,
    *,
    title: str,
    group_name: str,
    spot_ids: list[int],
    deadline: str | None,
    min_active_members: int = 1,
    class_name: str = "",
    term: str = "",
) -> int:
    """编辑任务标题/小组/路线/截止时间（v1.6，含延期）；邀请码、成员关系和状态保持不变。"""
    return execute(
        "UPDATE study_task SET title = %s, group_name = %s, class_name = %s, term = %s, "
        "spot_ids = %s, deadline = %s, min_active_members = %s WHERE id = %s",
        (
            title,
            group_name,
            class_name[:50],
            term[:32],
            ",".join(str(i) for i in spot_ids),
            deadline,
            max(1, min(9, int(min_active_members))),
            task_id,
        ),
    )


def get_by_id(task_id: int) -> dict | None:
    """按主键取任务；不存在返回 None。"""
    row = fetch_one(f"{TASK_SELECT} WHERE t.id = %s", (task_id,))
    return _task_row(row) if row else None


def get_by_code(code: str) -> dict | None:
    """按邀请码取任务（大小写不敏感由调用方统一转大写）。"""
    row = fetch_one(f"{TASK_SELECT} WHERE t.join_code = %s", (code,))
    return _task_row(row) if row else None


def list_admin(
    page: int, page_size: int, *, status: int | None = None, keyword: str = "", term: str = ""
) -> tuple[list[dict], int]:
    """管理端任务分页，按创建时间倒序；status/keyword 可选筛选。"""
    where = ["1 = 1"]
    params: list[Any] = []
    if status is not None:
        where.append("t.status = %s")
        params.append(status)
    if keyword:
        like = f"%{keyword}%"
        where.append(
            "(t.title LIKE %s OR t.group_name LIKE %s OR t.join_code LIKE %s "
            "OR t.class_name LIKE %s OR t.term LIKE %s)"
        )
        params.extend([like, like, like, like, like])
    if term:
        where.append("t.term = %s")
        params.append(term)
    clause = " AND ".join(where)
    total = int(
        fetch_value(f"SELECT COUNT(*) AS c FROM study_task t WHERE {clause}", params, 0) or 0
    )
    if total == 0:
        return [], 0
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"{TASK_SELECT} WHERE {clause} ORDER BY t.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_task_row(row) for row in rows], total


def list_for_user(user_id: int) -> list[dict]:
    """学生已加入的任务（带 join_time），按加入时间倒序。"""
    rows = fetch_all(
        "SELECT t.id, t.title, t.group_name, t.class_name, t.term, t.spot_ids, "
        "       t.min_active_members, t.join_code, t.deadline, t.status, "
        "       t.created_by, t.create_time, t.update_time, m.join_time, "
        "       (t.deadline IS NOT NULL AND t.deadline < NOW()) AS overdue "
        "FROM study_task_member m JOIN study_task t ON t.id = m.task_id "
        "WHERE m.user_id = %s ORDER BY m.join_time DESC, m.id DESC",
        (user_id,),
    )
    return [_task_row(row) for row in rows]


def is_member(task_id: int, user_id: int) -> bool:
    """该学生是否已经加入该任务。"""
    return bool(
        fetch_value(
            "SELECT 1 FROM study_task_member WHERE task_id = %s AND user_id = %s",
            (task_id, user_id),
        )
    )


def add_member(task_id: int, user_id: int) -> int:
    """加入任务（INSERT IGNORE 幂等）；返回实际插入行数 0/1。"""
    return execute(
        "INSERT IGNORE INTO study_task_member (task_id, user_id) VALUES (%s,%s)",
        (task_id, user_id),
    )


def members_for_tasks(task_ids: list[int] | None = None) -> list[dict]:
    """批量取任务成员（带昵称、脱敏设备号、账号状态与加入时间）。"""
    if task_ids is not None and not task_ids:
        return []
    sql = (
        "SELECT m.task_id, m.user_id, m.join_time, u.nickname, u.device_id, u.status "
        "FROM study_task_member m JOIN `user` u ON u.id = m.user_id "
    )
    params: list[Any] = []
    if task_ids is not None:
        placeholders = ",".join(["%s"] * len(task_ids))
        sql += f"WHERE m.task_id IN ({placeholders}) "
        params.extend(task_ids)
    sql += "ORDER BY m.join_time ASC, m.id ASC"
    rows = fetch_all(sql, params)
    return [
        {
            "task_id": int(row["task_id"]),
            "user_id": int(row["user_id"]),
            "nickname": row["nickname"],
            "device_id": mask_device(row["device_id"]),
            "user_status": int(row["status"]),
            "join_time": fmt_time(row["join_time"]),
        }
        for row in rows
    ]


def checkin_pairs(
    user_ids: list[int] | None = None, spot_ids: list[int] | None = None
) -> list[dict]:
    """按 (user_id, spot_id) 汇总每个成员在每个点位的最新盖章时间；用于派生进度。

    可选 spot_ids 只保留任务路线涉及的点位，避免把成员在其他点位的盖章也查回来
    （_compose 本就只按任务点位匹配，提前过滤不改变任何学情口径，只减少扫描/传输）；
    两个过滤条件都走既有 idx_user_time 前缀。
    """
    if user_ids is not None and not user_ids:
        return []
    if spot_ids is not None and not spot_ids:
        return []
    sql = (
        "SELECT user_id, spot_id, MAX(checkin_time) AS last_time FROM checkin "
    )
    params: list[Any] = []
    if user_ids is not None:
        placeholders = ",".join(["%s"] * len(user_ids))
        sql += f"WHERE user_id IN ({placeholders}) "
        params.extend(user_ids)
    if spot_ids is not None:
        unique_spot_ids = list(dict.fromkeys(int(spot_id) for spot_id in spot_ids))
        placeholders = ",".join(["%s"] * len(unique_spot_ids))
        sql += ("AND " if params else "WHERE ") + f"spot_id IN ({placeholders}) "
        params.extend(unique_spot_ids)
    sql += "GROUP BY user_id, spot_id"
    rows = fetch_all(sql, params)
    return [
        {
            "user_id": int(row["user_id"]),
            "spot_id": int(row["spot_id"]),
            "last_time": fmt_time(row["last_time"]),
        }
        for row in rows
    ]


def set_status(task_id: int, status: int) -> int:
    """结束/恢复任务，返回受影响行数（0 表示任务不存在）。"""
    return execute("UPDATE study_task SET status = %s WHERE id = %s", (status, task_id))


def delete_task(task_id: int) -> int:
    """删除任务；成员行由外键 ON DELETE CASCADE 一并清理。"""
    return execute("DELETE FROM study_task WHERE id = %s", (task_id,))


def archive_term(term: str) -> int:
    """按学期归档：把该 term 下所有 status=1 的任务结束（status=0），保留数据。"""
    return execute(
        "UPDATE study_task SET status = 0 WHERE term = %s AND status = 1", (term,)
    )


def get_evaluation(task_id: int) -> dict:
    """教师量规与评语；没有保存过时返回空模板（不写库）。"""
    row = fetch_one(
        "SELECT task_id, teacher_comment, rubric_json, updated_by, update_time "
        "FROM study_task_evaluation WHERE task_id = %s",
        (task_id,),
    )
    empty_rubric = {"participation": 0, "completion": 0, "inquiry": 0, "collaboration": 0}
    if not row:
        return {
            "task_id": task_id,
            "teacher_comment": "",
            "rubric": empty_rubric,
            "updated_by": "",
            "update_time": "",
        }
    try:
        raw_rubric = json.loads(row["rubric_json"] or "{}")
    except (TypeError, ValueError):
        raw_rubric = {}
    rubric = {
        key: max(0, min(5, int(raw_rubric.get(key) or 0)))
        if not isinstance(raw_rubric.get(key), bool)
        else 0
        for key in empty_rubric
    }
    return {
        "task_id": int(row["task_id"]),
        "teacher_comment": row["teacher_comment"] or "",
        "rubric": rubric,
        "updated_by": row["updated_by"] or "",
        "update_time": fmt_time(row["update_time"]),
    }


def save_evaluation(
    task_id: int, *, teacher_comment: str, rubric: dict, updated_by: str
) -> dict:
    execute(
        "INSERT INTO study_task_evaluation (task_id, teacher_comment, rubric_json, updated_by) "
        "VALUES (%s,%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE teacher_comment = VALUES(teacher_comment), "
        "rubric_json = VALUES(rubric_json), updated_by = VALUES(updated_by)",
        (task_id, teacher_comment[:1000], json.dumps(rubric, ensure_ascii=False), updated_by[:50]),
    )
    return get_evaluation(task_id)


def list_roster(task_id: int) -> list[str]:
    rows = fetch_all(
        "SELECT name FROM study_task_roster WHERE task_id = %s ORDER BY id ASC", (task_id,)
    )
    return [row["name"] for row in rows]


def replace_roster(task_id: int, names: list[str]) -> list[str]:
    """整表替换应到名单（去重保序）；存在重名时 MySQL 唯一键会拒绝重复。"""
    execute("DELETE FROM study_task_roster WHERE task_id = %s", (task_id,))
    for name in names:
        execute("INSERT INTO study_task_roster (task_id, name) VALUES (%s, %s)", (task_id, name))
    return list_roster(task_id)
