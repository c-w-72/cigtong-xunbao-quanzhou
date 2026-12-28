"""设备用户（user 表）读写。

分层位置：repository 层；被 auth.device_required、api/me、api/admin_users 调用。
依赖方向：repositories → db / utils。
关键约束：
- device_id 由前端生成 UUID，入库统一小写，避免同一设备出现大小写两条记录；
- 首次访问用 INSERT IGNORE 再 SELECT，并发下不会因唯一键 1062 失败；
- 对外一律返回脱敏后的 device_id（前 4 + **** + 后 4），原始值只用于查询。
"""

from __future__ import annotations

import secrets
from typing import Any
from uuid import uuid4

from pymysql.err import IntegrityError

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time

USER_COLUMNS = "id, device_id, nickname, avatar, status, create_time, last_active_time"


def mask_device(device_id: str) -> str:
    """把 UUID 脱敏成 `3f2a****9c1b`；长度不足时退化为全遮挡，绝不原样吐出。"""
    text = (device_id or "").strip()
    if len(text) < 8:
        return "****"
    return f"{text[:4]}****{text[-4:]}"


def public_view(row: dict) -> dict:
    """统一输出结构：device_id 脱敏，时间格式化成接口约定。"""
    return {
        "id": int(row["id"]),
        "device_id": mask_device(row["device_id"]),
        "nickname": row["nickname"],
        "avatar": row["avatar"],
        "status": int(row["status"]),
        "create_time": fmt_time(row["create_time"]),
        "last_active_time": fmt_time(row["last_active_time"]),
    }


def get_or_create_by_device(device_id: str) -> dict:
    """按 device_id 取用户，没有就创建；返回带 status 的完整行供权限判断。

    并发重复插入会被唯一键拦下（1062），这里捕获后直接再查一次，属于预期路径。
    """
    mapped = fetch_one(
        "SELECT u.id, u.device_id, u.nickname, u.avatar, u.status, u.create_time, u.last_active_time "
        "FROM user_device d JOIN `user` u ON u.id = d.user_id WHERE d.device_id = %s",
        (device_id,),
    )
    if mapped:
        execute("UPDATE `user` SET last_active_time = NOW() WHERE id = %s", (mapped["id"],))
        return mapped

    row = fetch_one(f"SELECT {USER_COLUMNS} FROM `user` WHERE device_id = %s", (device_id,))
    if row:
        execute("INSERT IGNORE INTO user_device (device_id, user_id) VALUES (%s, %s)", (device_id, row["id"]))
        execute("UPDATE `user` SET last_active_time = NOW() WHERE id = %s", (row["id"],))
        return row

    try:
        insert(
            "INSERT INTO `user` (device_id, nickname, avatar, status) VALUES (%s,%s,%s,%s)",
            (device_id, "研学同学", "", 1),
        )
    except IntegrityError:
        # 另一个请求刚插入了同一设备，忽略后走查询分支即可
        pass

    row = fetch_one(f"SELECT {USER_COLUMNS} FROM `user` WHERE device_id = %s", (device_id,))
    if not row:
        raise RuntimeError("设备用户创建失败")
    execute("INSERT IGNORE INTO user_device (device_id, user_id) VALUES (%s, %s)", (device_id, row["id"]))
    return row


def get_by_id(user_id: int) -> dict | None:
    """管理端按 id 取用户（含脱敏 device_id）。"""
    row = fetch_one(f"SELECT {USER_COLUMNS} FROM `user` WHERE id = %s", (user_id,))
    return public_view(row) if row else None


def update_profile(user_id: int, fields: dict[str, Any]) -> None:
    """只更新 nickname / avatar；调用方保证不把 status 传进来。"""
    sets = []
    params: list[Any] = []
    for key in ("nickname", "avatar"):
        if key in fields:
            sets.append(f"{key} = %s")
            params.append(fields[key])
    if not sets:
        return
    params.append(user_id)
    execute(f"UPDATE `user` SET {', '.join(sets)} WHERE id = %s", params)


def set_status(user_id: int, status: int) -> int:
    """启用/停用用户，返回受影响行数。"""
    return execute("UPDATE `user` SET status = %s WHERE id = %s", (status, user_id))


def list_users(
    page: int,
    page_size: int,
    *,
    keyword: str = "",
    status: int | None = None,
) -> tuple[list[dict], int]:
    """管理端用户分页：可按键名或设备号搜索，可按状态过滤。"""
    where = ["1 = 1"]
    params: list[Any] = []
    if keyword:
        like = f"%{keyword}%"
        where.append("(u.nickname LIKE %s OR u.device_id LIKE %s)")
        params.extend([like, like])
    if status is not None:
        where.append("u.status = %s")
        params.append(status)

    clause = " AND ".join(where)
    total = int(fetch_value(f"SELECT COUNT(*) AS c FROM `user` u WHERE {clause}", params, 0) or 0)
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    # 收藏/打卡数用 LEFT JOIN 聚合一次带出，避免逐行再查（原实现每页 2N 条 SQL）
    rows = fetch_all(
        f"SELECT {', '.join('u.' + column.strip() for column in USER_COLUMNS.split(','))}, "
        "COALESCE(f.c, 0) AS favorite_count, COALESCE(c.c, 0) AS checkin_count "
        "FROM `user` u "
        "LEFT JOIN (SELECT user_id, COUNT(*) AS c FROM favorite GROUP BY user_id) f ON f.user_id = u.id "
        "LEFT JOIN (SELECT user_id, COUNT(*) AS c FROM checkin GROUP BY user_id) c ON c.user_id = u.id "
        f"WHERE {clause} "
        "ORDER BY u.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    items = []
    for row in rows:
        item = public_view(row)
        # 列表额外带收藏/打卡数，教师一眼看出活跃度
        item["favorite_count"] = int(row["favorite_count"])
        item["checkin_count"] = int(row["checkin_count"])
        items.append(item)
    return items, total


BIND_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def ensure_bind_code(user_id: int) -> str:
    """确保用户有一个 8 位学习档案绑定码（用于新设备继承同一份研学档案）。"""
    current = fetch_value("SELECT bind_code FROM `user` WHERE id = %s", (user_id,))
    if current:
        return str(current)
    for _ in range(30):
        code = "".join(secrets.choice(BIND_ALPHABET) for _ in range(8))
        try:
            execute(
                "UPDATE `user` SET bind_code = %s WHERE id = %s AND bind_code IS NULL",
                (code, user_id),
            )
        except IntegrityError:
            continue
        saved = fetch_value("SELECT bind_code FROM `user` WHERE id = %s", (user_id,))
        if saved:
            return str(saved)
    raise RuntimeError("无法生成唯一的学习档案绑定码")


def find_by_bind_code(code: str) -> dict | None:
    row = fetch_one(
        f"SELECT {USER_COLUMNS} FROM `user` WHERE bind_code = %s", (code.strip().upper(),)
    )
    return row


def count_activity(user_id: int) -> int:
    """用户可迁移的学习记录数（0 才允许把新设备绑定到已有档案，避免静默丢数据）。"""
    tables = ("checkin", "favorite", "study_task_member", "chat_log", "quiz_attempt")
    parts = " + ".join(f"(SELECT COUNT(*) FROM {table} WHERE user_id = %s)" for table in tables)
    params = [user_id] * len(tables)
    row = fetch_one(f"SELECT ({parts}) AS total", params) or {}
    return int(row.get("total") or 0)


def bind_device_to_user(current_device: str, current_user_id: int, target_user_id: int) -> None:
    """把当前设备改绑到目标用户；若原用户是空白档案且无其他设备则清理。"""
    execute(
        "UPDATE user_device SET user_id = %s WHERE device_id = %s",
        (target_user_id, current_device),
    )
    if current_user_id != target_user_id:
        remaining = int(
            fetch_value(
                "SELECT COUNT(*) AS c FROM user_device WHERE user_id = %s", (current_user_id,), 0
            )
            or 0
        )
        if remaining == 0 and count_activity(current_user_id) == 0:
            execute("DELETE FROM `user` WHERE id = %s", (current_user_id,))


def detach_device_to_new_user(current_device: str, current_user_id: int) -> dict:
    """把当前设备切换为一个全新的空档案（原档案可通过绑定码找回）。"""
    new_device = str(uuid4())
    new_user_id = insert(
        "INSERT INTO `user` (device_id, nickname, avatar, status) VALUES (%s,%s,%s,%s)",
        (new_device, "研学同学", "", 1),
    )
    execute(
        "INSERT INTO user_device (device_id, user_id) VALUES (%s, %s) "
        "ON DUPLICATE KEY UPDATE user_id = VALUES(user_id)",
        (current_device, new_user_id),
    )
    row = fetch_one(f"SELECT {USER_COLUMNS} FROM `user` WHERE id = %s", (new_user_id,))
    if not row:
        raise RuntimeError("无法创建新档案")
    return row
