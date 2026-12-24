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

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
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
    # 管理端列表要看到上下架状态；公开接口不带这列，自然就不会出现 status
    if "status" in row:
        data["status"] = int(row["status"])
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


# ---------------------------------------------------------------------------
# 以下为管理端专用：不过滤上架状态，且允许写操作
# ---------------------------------------------------------------------------


def list_all(
    page: int,
    page_size: int,
    *,
    keyword: str = "",
    district: str = "",
    category: str = "",
    status: int | None = None,
) -> tuple[list[dict], int]:
    """管理端分页列表：包含下架景点，可按 status 过滤。"""
    where = ["1 = 1"]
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
    if status is not None:
        where.append("status = %s")
        params.append(status)

    clause = " AND ".join(where)
    total = int(fetch_value(f"SELECT COUNT(*) AS c FROM scenic_spot WHERE {clause}", params, 0) or 0)
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT {SPOT_COLUMNS}, status, description, create_time, update_time "
        f"FROM scenic_spot WHERE {clause} "
        "ORDER BY sort_order ASC, id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_spot_row(row, detail=True) for row in rows], total


def get_any(spot_id: int) -> dict | None:
    """按 id 取景点（无视上下架），管理端编辑与删除前用它判断存在性。"""
    row = fetch_one(
        f"SELECT {SPOT_COLUMNS}, status, description, create_time, update_time "
        "FROM scenic_spot WHERE id = %s",
        (spot_id,),
    )
    return _spot_row(row, detail=True) if row else None


def get_many(spot_ids: list[int]) -> dict[int, dict]:
    """按 id 批量取景点（无视上下架），返回 {id: spot}；缺失的 id 不出现在结果中。

    供学情投影 ``_compose`` 一次取齐当前页所有任务涉及的点位，替代逐点位查询；
    不存在的 id 由调用方按业务兜底，不在这里抛错。
    """
    unique_ids = list(dict.fromkeys(int(spot_id) for spot_id in spot_ids))
    if not unique_ids:
        return {}
    placeholders = ",".join(["%s"] * len(unique_ids))
    rows = fetch_all(
        f"SELECT {SPOT_COLUMNS}, status, description, create_time, update_time "
        f"FROM scenic_spot WHERE id IN ({placeholders})",
        unique_ids,
    )
    return {int(row["id"]): _spot_row(row, detail=True) for row in rows}


def name_taken(name: str, exclude_id: int | None = None) -> bool:
    """判断景点名是否已被占用；编辑时用 exclude_id 排除自己，避免改别的字段就撞 409。"""
    if exclude_id is None:
        return bool(fetch_value("SELECT 1 FROM scenic_spot WHERE name = %s", (name,)))
    return bool(
        fetch_value("SELECT 1 FROM scenic_spot WHERE name = %s AND id <> %s", (name, exclude_id))
    )


def create(data: dict) -> int:
    """插入景点并返回新 id；字段在本函数里定序，调用方只需传已校验的 dict。"""
    return insert(
        "INSERT INTO scenic_spot "
        "(name, category, district, lng, lat, address, open_time, ticket, image, "
        " summary, description, status, is_recommend, sort_order) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            data["name"],
            data["category"],
            data["district"],
            data["lng"],
            data["lat"],
            data.get("address", ""),
            data.get("open_time", ""),
            data.get("ticket", ""),
            data.get("image", ""),
            data["summary"],
            data.get("description", ""),
            data.get("status", 1),
            data.get("is_recommend", 0),
            data.get("sort_order", 0),
        ),
    )


def update(spot_id: int, data: dict) -> int:
    """整行更新景点可编辑字段，返回受影响行数（0 表示记录已不存在）。"""
    return execute(
        "UPDATE scenic_spot SET name=%s, category=%s, district=%s, lng=%s, lat=%s, "
        "address=%s, open_time=%s, ticket=%s, image=%s, summary=%s, description=%s, "
        "status=%s, is_recommend=%s, sort_order=%s WHERE id=%s",
        (
            data["name"],
            data["category"],
            data["district"],
            data["lng"],
            data["lat"],
            data.get("address", ""),
            data.get("open_time", ""),
            data.get("ticket", ""),
            data.get("image", ""),
            data["summary"],
            data.get("description", ""),
            data.get("status", 1),
            data.get("is_recommend", 0),
            data.get("sort_order", 0),
            spot_id,
        ),
    )


def child_counts(spot_id: int) -> dict[str, int]:
    """统计四张子表对该景点的引用数，删除被引用时用来回 409 并说明卡在哪。"""
    return {
        "guides": int(
            fetch_value("SELECT COUNT(*) AS c FROM guide_text WHERE spot_id = %s", (spot_id,), 0)
            or 0
        ),
        "favorites": int(
            fetch_value("SELECT COUNT(*) AS c FROM favorite WHERE spot_id = %s", (spot_id,), 0) or 0
        ),
        "checkins": int(
            fetch_value("SELECT COUNT(*) AS c FROM checkin WHERE spot_id = %s", (spot_id,), 0) or 0
        ),
        "chat_logs": int(
            fetch_value("SELECT COUNT(*) AS c FROM chat_log WHERE spot_id = %s", (spot_id,), 0) or 0
        ),
    }


def delete(spot_id: int) -> int:
    """物理删除景点，返回受影响行数；调用方必须先确认无子表引用。"""
    return execute("DELETE FROM scenic_spot WHERE id = %s", (spot_id,))


def set_status(spot_id: int, status: int) -> int:
    """上下架：返回受影响行数，0 表示记录不存在。"""
    return execute("UPDATE scenic_spot SET status = %s WHERE id = %s", (status, spot_id))


def set_sort(spot_id: int, sort_order: int) -> int:
    """改排序值：返回受影响行数，0 表示记录不存在（同值更新也算 0）。"""
    return execute("UPDATE scenic_spot SET sort_order = %s WHERE id = %s", (sort_order, spot_id))


# ---------------------------------------------------------------------------
# 管理端讲解词
# ---------------------------------------------------------------------------


def list_guides_admin(
    page: int,
    page_size: int,
    *,
    spot_id: int | None = None,
    keyword: str = "",
) -> tuple[list[dict], int]:
    """管理端讲解词分页：可按 spot_id 过滤，关键词匹配标题与正文，并附景点名。"""
    where = ["1 = 1"]
    params: list[Any] = []
    if spot_id is not None:
        where.append("g.spot_id = %s")
        params.append(spot_id)
    if keyword:
        like = f"%{keyword}%"
        where.append("(g.title LIKE %s OR g.content LIKE %s)")
        params.extend([like, like])

    clause = " AND ".join(where)
    total = int(
        fetch_value(f"SELECT COUNT(*) AS c FROM guide_text g WHERE {clause}", params, 0) or 0
    )
    if total == 0:
        return [], 0

    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT g.id, g.spot_id, g.title, g.content, g.source, g.sort_order, g.create_time, "
        "       s.name AS spot_name "
        f"FROM guide_text g JOIN scenic_spot s ON s.id = g.spot_id WHERE {clause} "
        "ORDER BY g.spot_id ASC, g.sort_order ASC, g.id ASC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    items = []
    for row in rows:
        item = _guide_row(row)
        # 列表需要景点名，编辑弹窗也靠 spot_id 回填
        item["spot_name"] = row["spot_name"]
        items.append(item)
    return items, total


def get_guide(guide_id: int) -> dict | None:
    """按 id 取单条讲解词（含景点名），编辑与删除前用它判断存在性。"""
    row = fetch_one(
        f"SELECT {GUIDE_COLUMNS}, (SELECT name FROM scenic_spot WHERE id = guide_text.spot_id) "
        "AS spot_name FROM guide_text WHERE id = %s",
        (guide_id,),
    )
    if not row:
        return None
    item = _guide_row(row)
    item["spot_name"] = row["spot_name"]
    return item


def spot_exists(spot_id: int) -> bool:
    """判断景点是否存在（含下架），新增/改讲解词时用它挡 404。"""
    return bool(fetch_value("SELECT 1 FROM scenic_spot WHERE id = %s", (spot_id,)))


def create_guide(data: dict) -> int:
    """新增讲解词，返回新 id。"""
    return insert(
        "INSERT INTO guide_text (spot_id, title, content, source, sort_order) "
        "VALUES (%s,%s,%s,%s,%s)",
        (
            data["spot_id"],
            data["title"],
            data["content"],
            data.get("source", ""),
            data.get("sort_order", 0),
        ),
    )


def update_guide(guide_id: int, data: dict) -> int:
    """整行更新讲解词，返回受影响行数。"""
    return execute(
        "UPDATE guide_text SET spot_id=%s, title=%s, content=%s, source=%s, sort_order=%s "
        "WHERE id=%s",
        (
            data["spot_id"],
            data["title"],
            data["content"],
            data.get("source", ""),
            data.get("sort_order", 0),
            guide_id,
        ),
    )


def delete_guide(guide_id: int) -> int:
    """物理删除讲解词，返回受影响行数。"""
    return execute("DELETE FROM guide_text WHERE id = %s", (guide_id,))
