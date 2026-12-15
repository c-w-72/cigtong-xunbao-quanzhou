"""教师工作台（看板）的聚合查询。

分层位置：repository 层；只读，全部走现有 7 张表，不新增表。
依赖方向：repositories → db / utils。
关键约束：
- 所有 SQL 参数化；日期按会话时区（东八区）统计；
- 只暴露聚合数与最近若干条预览，教师端原始设备号不下发；
- 一次请求返回 5 组数据，供教师端首页一次渲染。
"""

from __future__ import annotations

from datetime import date, timedelta

from ..db import fetch_all, fetch_value
from ..utils import fmt_time


def _count(table: str, where: str = "", params: tuple = ()) -> int:
    """计数快捷方法；where 只允许写固定片段，值走参数。"""
    clause = f" WHERE {where}" if where else ""
    return int(fetch_value(f"SELECT COUNT(*) AS c FROM {table}{clause}", params, 0) or 0)


def summary() -> dict:
    """返回教师工作台需要的 5 组数据。"""
    counts = {
        "students": _count("`user`"),
        "spots": _count("scenic_spot"),
        "spots_published": _count("scenic_spot", "status = 1"),
        "guides": _count("guide_text"),
        "favorites": _count("favorite"),
        "checkins": _count("checkin"),
        "ai_logs": _count("chat_log"),
        "bad_logs": _count("chat_log", "is_bad = 1"),
    }

    # 近 7 天（含今天）盖章数：先取库里的按天计数，再补齐没有数据的日期
    rows = fetch_all(
        "SELECT DATE(checkin_time) AS d, COUNT(*) AS c FROM checkin "
        "WHERE checkin_time >= CURDATE() - INTERVAL 6 DAY GROUP BY DATE(checkin_time)"
    )
    by_day = {str(row["d"]): int(row["c"]) for row in rows}
    today = date.today()
    trend = []
    for offset in range(6, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        trend.append({"date": day, "count": by_day.get(day, 0)})

    top_spots = fetch_all(
        "SELECT s.id, s.name, COUNT(*) AS c FROM checkin c "
        "JOIN scenic_spot s ON s.id = c.spot_id "
        "GROUP BY s.id, s.name ORDER BY c DESC, s.id ASC LIMIT 5"
    )
    top_spots_result = [
        {"id": int(row["id"]), "name": row["name"], "count": int(row["c"])} for row in top_spots
    ]

    recent_checkins = fetch_all(
        "SELECT c.id, c.spot_id, s.name AS spot_name, u.nickname, c.distance_m, c.checkin_time "
        "FROM checkin c JOIN `user` u ON u.id = c.user_id JOIN scenic_spot s ON s.id = c.spot_id "
        "ORDER BY c.checkin_time DESC, c.id DESC LIMIT 5"
    )
    recent_checkins_result = [
        {
            "id": int(row["id"]),
            "spot_id": int(row["spot_id"]),
            "spot_name": row["spot_name"],
            "nickname": row["nickname"],
            "distance_m": int(row["distance_m"]),
            "checkin_time": fmt_time(row["checkin_time"]),
        }
        for row in recent_checkins
    ]

    recent_ai_logs = fetch_all(
        "SELECT l.id, l.spot_id, s.name AS spot_name, l.question, l.answer, l.is_bad, l.create_time "
        "FROM chat_log l LEFT JOIN scenic_spot s ON s.id = l.spot_id "
        "ORDER BY l.create_time DESC, l.id DESC LIMIT 5"
    )
    recent_ai_logs_result = [
        {
            "id": int(row["id"]),
            "spot_id": int(row["spot_id"]) if row["spot_id"] is not None else None,
            "spot_name": row["spot_name"],
            "question": row["question"],
            "answer_preview": (row["answer"] or "")[:80],
            "is_bad": int(row["is_bad"]),
            "create_time": fmt_time(row["create_time"]),
        }
        for row in recent_ai_logs
    ]

    return {
        "counts": counts,
        "trend": trend,
        "top_spots": top_spots_result,
        "recent_checkins": recent_checkins_result,
        "recent_ai_logs": recent_ai_logs_result,
    }
