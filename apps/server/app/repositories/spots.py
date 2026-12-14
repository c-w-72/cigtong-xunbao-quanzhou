"""景点与讲解词的只读查询。

分层位置：repository 层，只拼 SQL 和整理字段，不判断 HTTP 状态码。
依赖方向：repositories → db / utils；api 层再调用本模块。
关键约束：
- 只返回上架（status=1）景点；下架景点由 api 层统一翻成 404。
- 列表排序固定 `sort_order ASC, id DESC`，与接口文档一致，前端不用再排。
- DECIMAL 字段（lng / lat）在出库时转 float，否则 jsonify 会因 Decimal 序列化失败。
"""

from __future__ import annotations

from typing import Any

from ..db import fetch_all, fetch_one, fetch_value
from ..utils import fmt_time

# 列表和详情共用的字段；详情在此基础上补 description 与时间
SPOT_COLUMNS = (
    "id, name, category, district, lng, lat, address, open_time, ticket, "
    "image, summary, is_recommend, sort_order"
)

GUIDE_COLUMNS = "id, spot_id, title, content, source, sort_order, create_time"


def _spot_row(row: dict, *, detail: bool = False) -> dict:
    """把一行 scenic_spot 整理成接口字段；details=True 时补描述与时间。"""
    data: dict[str, Any] = {
        "id": int(row["id"]),
        "name": row["name"],
        "category": row["category"],
        "district": row["district"],
        "lng": float(row["lng"]),
        "lat": float(row["lat"]),
        "address": row["address"],
        "open_time": row["open_time"],
        "ticket": row["ticket"],
        "image": row["image"],
        "summary": row["summary"],
        "is_recommend": int(row["is_recommend"]),
        "sort_order": int(row["sort_order"]),
    }
    if detail:
        data["description"] = row["description"] or ""
        data["create_time"] = fmt_time(row["create_time"])
        data["update_time"] = fmt_time(row["update_time"])
    return data


def _guide_row(row: dict) -> dict:
    """讲解词统一输出结构，sort_order 转 int 便于前端稳定排序。"""
    return {
        "id": int(row["id"]),
        "spot_id": int(row["spot_id"]),
        "title": row["title"],
        "content": row["content"],
        "source": row["source"],
        "sort_order": int(row["sort_order"]),
        "create_time": fmt_time(row["create_time"]),
    }


def list_published(
    page: int,
    page_size: int,
    *,
    keyword: str = "",
    district: str = "",
    category: str = "",
    recommend: int | None = None,
) -> tuple[list[dict], int]:
    """分页查上架景点，返回 (列表, 总数)。

    关键词同时匹配名称、简介与地址；district / category 精确匹配；recommend 只认 0 / 1。
    """
    where = ["status = 1"]
    params: list[Any] = []

    if keyword:
        like = f"%{keyword}%"
        where.append("(name LIKE %s OR summary LIKE %s OR address LIKE %s)")
        params.extend([like, like, like])
    if district:
        where.append("district = %s")
        params.append(district)
    if category:
        where.append("category = %s")
        params.append(category)
    if recommend is not None:
        where.append("is_recommend = %s")
        params.append(recommend)

    # where 里只有固定片段，用户输入全部走 %s 参数，不存在拼接注入
    clause = " AND ".join(where)
    total = int(fetch_value(f"SELECT COUNT(*) AS c FROM scenic_spot WHERE {clause}", params, 0) or 0)
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT {SPOT_COLUMNS} FROM scenic_spot WHERE {clause} "
        "ORDER BY sort_order ASC, id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_spot_row(row) for row in rows], total


def get_published(spot_id: int) -> dict | None:
    """按 id 取上架景点详情；不存在或已下架都返回 None，由 api 层给 404。"""
    row = fetch_one(
        f"SELECT {SPOT_COLUMNS}, description, status, create_time, update_time "
        "FROM scenic_spot WHERE id = %s AND status = 1",
        (spot_id,),
    )
    return _spot_row(row, detail=True) if row else None


def is_published(spot_id: int) -> bool:
    """判断景点是否存在且上架；讲解词列表用它区分「景点 404」与「讲解词为空」。"""
    return bool(fetch_value("SELECT 1 FROM scenic_spot WHERE id = %s AND status = 1", (spot_id,)))


def list_guides(spot_id: int, page: int = 1, page_size: int = 10) -> tuple[list[dict], int]:
    """分页取某个景点的讲解词，按 sort_order ASC, id ASC 排。"""
    total = int(
        fetch_value("SELECT COUNT(*) AS c FROM guide_text WHERE spot_id = %s", (spot_id,), 0) or 0
    )
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT {GUIDE_COLUMNS} FROM guide_text WHERE spot_id = %s "
        "ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s",
        (spot_id, page_size, offset),
    )
    return [_guide_row(row) for row in rows], total


def list_guides_all(spot_id: int) -> list[dict]:
    """取某景点全部讲解词，用于详情页一次性带出（详情不分页，按数量上限 200 控制）。"""
    rows = fetch_all(
        f"SELECT {GUIDE_COLUMNS} FROM guide_text WHERE spot_id = %s "
        "ORDER BY sort_order ASC, id ASC LIMIT 200",
        (spot_id,),
    )
    return [_guide_row(row) for row in rows]


def is_favorite(spot_id: int, device_id: str) -> bool:
    """判断该设备是否已收藏此景点；没有 X-Device-Id 时调用方直接给 False。"""
    return bool(
        fetch_value(
            "SELECT 1 FROM favorite f JOIN `user` u ON u.id = f.user_id "
            "WHERE u.device_id = %s AND f.spot_id = %s",
            (device_id, spot_id),
        )
    )
