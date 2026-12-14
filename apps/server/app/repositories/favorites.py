"""收藏读写（favorite 表）。

分层位置：repository 层；api/favorites 调用。
依赖方向：repositories → db / utils。
关键约束：
- 表上已有 UNIQUE(user_id, spot_id)，收藏用 INSERT IGNORE：重复收藏返回成功但库内仍 1 行；
- 取消收藏删 0 行也算成功，接口保持幂等；
- favorite 只对存在且上架的景点开放，由 api 层先查景点再调这里。
"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_value
from ..utils import fmt_time


def add(user_id: int, spot_id: int) -> None:
    """幂等收藏：INSERT IGNORE 让重复请求不报错。"""
    execute(
        "INSERT IGNORE INTO favorite (user_id, spot_id) VALUES (%s,%s)",
        (user_id, spot_id),
    )


def remove(user_id: int, spot_id: int) -> int:
    """取消收藏，返回删除行数（0 也表示成功，接口不区分）。"""
    return execute("DELETE FROM favorite WHERE user_id = %s AND spot_id = %s", (user_id, spot_id))


def exists(user_id: int, spot_id: int) -> bool:
    """是否已收藏。"""
    return bool(
        fetch_value("SELECT 1 FROM favorite WHERE user_id = %s AND spot_id = %s", (user_id, spot_id))
    )


def list_by_user(user_id: int) -> list[dict]:
    """我收藏的景点列表（时间倒序），带景点名、封面与摘要供学生端直接渲染。"""
    rows = fetch_all(
        "SELECT f.spot_id, f.create_time, s.name, s.category, s.district, s.image, s.summary, "
        "       s.lng, s.lat "
        "FROM favorite f JOIN scenic_spot s ON s.id = f.spot_id "
        "WHERE f.user_id = %s AND s.status = 1 "
        "ORDER BY f.create_time DESC, f.id DESC",
        (user_id,),
    )
    return [
        {
            "spot_id": int(row["spot_id"]),
            "name": row["name"],
            "category": row["category"],
            "district": row["district"],
            "image": row["image"],
            "summary": row["summary"],
            "lng": float(row["lng"]),
            "lat": float(row["lat"]),
            "create_time": fmt_time(row["create_time"]),
        }
        for row in rows
    ]


def count_by_spot(spot_id: int) -> int:
    """某景点被收藏次数，删除景点前的 409 计数也会用到。"""
    return int(fetch_value("SELECT COUNT(*) AS c FROM favorite WHERE spot_id = %s", (spot_id,), 0) or 0)
