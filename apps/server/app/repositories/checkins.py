"""打卡读写（checkin 表）。

分层位置：repository 层；api/checkins 负责算距离与判半径，本模块只管落库与查询。
依赖方向：repositories → db / utils / users.mask_device。
关键约束：
- distance_m / radius_m 一律由服务端计算后写入，绝不接受前端传的距离；
- 我的打卡按时间倒序，附景点名，学生端「研学护照」直接按它渲染盖章。
"""

from __future__ import annotations

from typing import Any

from ..db import fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time
from .users import mask_device


def create(
    user_id: int,
    spot_id: int,
    lat: float,
    lng: float,
    distance_m: int,
    radius_m: int,
    note: str = "",
    photo: str = "",
) -> int:
    """写一条打卡记录，返回自增 id。"""
    return insert(
        "INSERT INTO checkin (user_id, spot_id, lat, lng, distance_m, radius_m, note, photo) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (user_id, spot_id, lat, lng, distance_m, radius_m, note[:500], photo[:255]),
    )


def list_mine(user_id: int, page: int, page_size: int) -> tuple[list[dict], int]:
    """我的打卡分页，时间倒序，附景点名与封面。"""
    total = int(fetch_value("SELECT COUNT(*) AS c FROM checkin WHERE user_id = %s", (user_id,), 0) or 0)
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT c.id, c.spot_id, c.lat, c.lng, c.distance_m, c.radius_m, c.note, c.photo, "
        "       c.checkin_time, "
        "       s.name AS spot_name, s.district, s.image "
        "FROM checkin c JOIN scenic_spot s ON s.id = c.spot_id "
        "WHERE c.user_id = %s ORDER BY c.checkin_time DESC, c.id DESC LIMIT %s OFFSET %s",
        (user_id, page_size, offset),
    )
    return [_mine_row(row) for row in rows], total


def _mine_row(row: dict) -> dict:
    """学生端打卡记录结构。"""
    return {
        "id": int(row["id"]),
        "spot_id": int(row["spot_id"]),
        "spot_name": row["spot_name"],
        "district": row["district"],
        "image": row["image"],
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "distance_m": int(row["distance_m"]),
        "radius_m": int(row["radius_m"]),
        "note": row.get("note") or "",
        "photo": row.get("photo") or "",
        "checkin_time": fmt_time(row["checkin_time"]),
    }


def _admin_row(row: dict) -> dict:
    """管理端打卡记录结构：多带用户与脱敏设备号。"""
    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "nickname": row["nickname"],
        "device_id": mask_device(row["device_id"]),
        "spot_id": int(row["spot_id"]),
        "spot_name": row["spot_name"],
        "distance_m": int(row["distance_m"]),
        "radius_m": int(row["radius_m"]),
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "note": row.get("note") or "",
        "photo": row.get("photo") or "",
        "checkin_time": fmt_time(row["checkin_time"]),
    }


def _filters(
    *,
    spot_id: int | None = None,
    keyword: str = "",
    start_date: str = "",
    end_date: str = "",
) -> tuple[str, list[Any]]:
    """管理端列表与导出共用的筛选条件，保证「看到什么就导出什么」。"""
    where = ["1 = 1"]
    params: list[Any] = []
    if spot_id is not None:
        where.append("c.spot_id = %s")
        params.append(spot_id)
    if keyword:
        like = f"%{keyword}%"
        where.append("(s.name LIKE %s OR u.nickname LIKE %s)")
        params.extend([like, like])
    if start_date:
        where.append("c.checkin_time >= %s")
        params.append(f"{start_date} 00:00:00")
    if end_date:
        where.append("c.checkin_time <= %s")
        params.append(f"{end_date} 23:59:59")
    return " AND ".join(where), params


ADMIN_SELECT = (
    "SELECT c.id, c.user_id, u.nickname, u.device_id, c.spot_id, s.name AS spot_name, "
    "       c.distance_m, c.radius_m, c.lat, c.lng, c.note, c.photo, c.checkin_time "
    "FROM checkin c JOIN `user` u ON u.id = c.user_id JOIN scenic_spot s ON s.id = c.spot_id "
)


def list_admin(
    page: int,
    page_size: int,
    *,
    spot_id: int | None = None,
    keyword: str = "",
    start_date: str = "",
    end_date: str = "",
) -> tuple[list[dict], int]:
    """管理端打卡分页（教师看板 / 盖章记录页）。"""
    clause, params = _filters(
        spot_id=spot_id, keyword=keyword, start_date=start_date, end_date=end_date
    )
    total = int(
        fetch_value(
            "SELECT COUNT(*) AS c FROM checkin c "
            "JOIN `user` u ON u.id = c.user_id JOIN scenic_spot s ON s.id = c.spot_id "
            f"WHERE {clause}",
            params,
            0,
        )
        or 0
    )
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    rows = fetch_all(
        f"{ADMIN_SELECT} WHERE {clause} ORDER BY c.checkin_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_admin_row(row) for row in rows], total


def export_rows(
    *,
    spot_id: int | None = None,
    keyword: str = "",
    start_date: str = "",
    end_date: str = "",
    limit: int = 5000,
) -> list[dict]:
    """导出用：不分页，但设上限 5000 行，避免一次拉爆内存。"""
    clause, params = _filters(
        spot_id=spot_id, keyword=keyword, start_date=start_date, end_date=end_date
    )
    rows = fetch_all(
        f"{ADMIN_SELECT} WHERE {clause} ORDER BY c.checkin_time DESC, c.id DESC LIMIT %s",
        [*params, limit],
    )
    return [_admin_row(row) for row in rows]


def notes_for_users(
    user_ids: list[int], spot_ids: list[int] | None = None, limit: int = 30
) -> list[dict]:
    """小组成员的观察笔记（非空），供 AI 研学报告使用；按时间倒序、限条数。"""
    if not user_ids:
        return []
    placeholders = ",".join(["%s"] * len(user_ids))
    sql = (
        "SELECT c.user_id, u.nickname, c.spot_id, s.name AS spot_name, c.note, c.photo, "
        "       c.checkin_time FROM checkin c "
        "JOIN `user` u ON u.id = c.user_id JOIN scenic_spot s ON s.id = c.spot_id "
        f"WHERE c.user_id IN ({placeholders}) AND c.note <> '' "
    )
    params: list[Any] = list(user_ids)
    if spot_ids:
        placeholders2 = ",".join(["%s"] * len(spot_ids))
        sql += f"AND c.spot_id IN ({placeholders2}) "
        params.extend(spot_ids)
    sql += "ORDER BY c.checkin_time DESC, c.id DESC LIMIT %s"
    params.append(max(1, min(100, int(limit))))
    rows = fetch_all(sql, params)
    return [
        {
            "user_id": int(row["user_id"]),
            "nickname": row["nickname"],
            "spot_id": int(row["spot_id"]),
            "spot_name": row["spot_name"],
            "note": row["note"],
            "has_photo": bool(row.get("photo")),
            "checkin_time": fmt_time(row["checkin_time"]),
        }
        for row in rows
    ]


def weekly_summary() -> dict:
    """近 7 天打卡概览：次数、参与学生数、覆盖点位数（用于自动周报）。"""
    row = fetch_one(
        "SELECT COUNT(*) AS checkins, COUNT(DISTINCT user_id) AS students, "
        "       COUNT(DISTINCT spot_id) AS spots "
        "FROM checkin WHERE checkin_time >= DATE_SUB(NOW(), INTERVAL 7 DAY)"
    ) or {}
    return {
        "checkins": int(row.get("checkins") or 0),
        "students": int(row.get("students") or 0),
        "spots": int(row.get("spots") or 0),
    }
