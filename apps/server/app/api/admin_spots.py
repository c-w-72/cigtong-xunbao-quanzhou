"""管理端景点与图片上传接口（任务二）。

分层位置：api 层；鉴权用 auth.admin_required，SQL 在 repositories.spots，落盘在 upload。
依赖方向：api → auth / repositories / upload / utils / errors / response。
关键约束：
- 全部接口要求 Bearer token，未登录统一 401。
- 缺字段 / 坐标越界 / status 非 0-1 → 400 且 errors 带字段名。
- 重名 → 409；不存在 → 404；被四张子表引用时删除 → 409 并回各项计数。
"""

from __future__ import annotations

from flask import Blueprint, request
from pymysql.err import IntegrityError

from ..auth import admin_required
from ..errors import BizError
from ..repositories import spots as spot_repo
from ..response import ok, page_data
from ..upload import save_image
from ..utils import json_body, page_args, path_id, require_fields

admin_spots_bp = Blueprint("admin_spots", __name__)

REQUIRED_FIELDS = ["name", "category", "district", "lng", "lat", "summary"]


def _number(value, field: str, minimum: float, maximum: float) -> float:
    """把经纬度转成 float 并校验范围；空值、非数字、越界都抛 400。"""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "必须是数字"}]) from exc
    if not minimum <= number <= maximum:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"必须在 {minimum} 到 {maximum} 之间"}],
        )
    return number


def _choice(value, field: str, allowed: set[int], default: int) -> int:
    """把 0/1 这类开关转成 int；允许缺省，传了非法值就 400。"""
    if value is None or value == "":
        return default
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "必须是整数"}]) from exc
    if number not in allowed:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"只能是 {'/'.join(map(str, sorted(allowed)))}"}],
        )
    return number


def _text(value, field: str, limit: int, required: bool = False) -> str:
    """取字符串字段并截断超长；必填字段为空时抛 400。"""
    text = "" if value is None else str(value).strip()
    if required and not text:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "不能为空"}])
    if len(text) > limit:
        raise BizError(
            400, "参数错误", errors=[{"field": field, "message": f"不能超过 {limit} 个字符"}]
        )
    return text


def _payload(data: dict) -> dict:
    """校验并整理景点请求体，返回可直接入库的 dict。"""
    require_fields(data, REQUIRED_FIELDS)
    return {
        "name": _text(data.get("name"), "name", 100, required=True),
        "category": _text(data.get("category"), "category", 32, required=True),
        "district": _text(data.get("district"), "district", 32, required=True),
        "summary": _text(data.get("summary"), "summary", 500, required=True),
        "description": _text(data.get("description"), "description", 5000),
        "address": _text(data.get("address"), "address", 255),
        "open_time": _text(data.get("open_time"), "open_time", 120),
        "ticket": _text(data.get("ticket"), "ticket", 120),
        "image": _text(data.get("image"), "image", 255),
        "lng": _number(data.get("lng"), "lng", -180, 180),
        "lat": _number(data.get("lat"), "lat", -90, 90),
        "status": _choice(data.get("status"), "status", {0, 1}, 1),
        "is_recommend": _choice(data.get("is_recommend"), "is_recommend", {0, 1}, 0),
        "sort_order": _choice_int(data.get("sort_order"), "sort_order", 0),
    }


def _choice_int(value, field: str, default: int) -> int:
    """排序值只要求是整数，允许负数（置顶用负数更顺手）。"""
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "必须是整数"}]) from exc


@admin_spots_bp.get("/admin/spots")
@admin_required
def list_spots():
    """GET /api/admin/spots：包含下架景点的分页列表。

    查询参数：page、page_size、keyword、district、category、status(0/1)。
    返回：{list, page, page_size, total}；status 非 0/1 或分页越界 400。
    """
    page, page_size = page_args()
    status_arg = request.args.get("status", "").strip()
    status: int | None = None
    if status_arg != "":
        if status_arg not in {"0", "1"}:
            raise BizError(400, "参数错误", errors=[{"field": "status", "message": "只能是 0 或 1"}])
        status = int(status_arg)

    items, total = spot_repo.list_all(
        page,
        page_size,
        keyword=request.args.get("keyword", "").strip(),
        district=request.args.get("district", "").strip(),
        category=request.args.get("category", "").strip(),
        status=status,
    )
    return ok(page_data(items, page, page_size, total))


@admin_spots_bp.post("/admin/spots")
@admin_required
def create_spot():
    """POST /api/admin/spots：新增景点，成功返回 {id}。

    缺字段 400；同名 409（依赖数据库唯一键 uk_name 兜底）。
    """
    data = _payload(json_body())
    if spot_repo.name_taken(data["name"]):
        raise BizError(409, "景点名称已存在")
    try:
        spot_id = spot_repo.create(data)
    except IntegrityError:
        # 并发下“先查后插”可能同时通过预检，这里用唯一键兜底，保证返回 409 而不是 500
        raise BizError(409, "景点名称已存在") from None
    return ok({"id": spot_id})


@admin_spots_bp.put("/admin/spots/<spot_id>")
@admin_required
def update_spot(spot_id: str):
    """PUT /api/admin/spots/{id}：整行更新，成功返回 {id}。

    不存在 404；改名撞到别的景点 409。
    """
    number = path_id(spot_id)
    if not spot_repo.get_any(number):
        raise BizError(404, "景点不存在")
    data = _payload(json_body())
    if spot_repo.name_taken(data["name"], exclude_id=number):
        raise BizError(409, "景点名称已存在")
    try:
        spot_repo.update(number, data)
    except IntegrityError:
        raise BizError(409, "景点名称已存在") from None
    return ok({"id": number})


@admin_spots_bp.delete("/admin/spots/<spot_id>")
@admin_required
def delete_spot(spot_id: str):
    """DELETE /api/admin/spots/{id}：无引用才删，返回 {deleted: true}。

    不存在 404；讲解词/收藏/打卡/问答任一张表还有记录 → 409，data 带四类计数。
    """
    number = path_id(spot_id)
    if not spot_repo.get_any(number):
        raise BizError(404, "景点不存在")

    counts = spot_repo.child_counts(number)
    if any(counts.values()):
        raise BizError(409, "该景点仍有关联数据，不能删除", data={"id": number, **counts})

    spot_repo.delete(number)
    return ok({"deleted": True})


@admin_spots_bp.patch("/admin/spots/<spot_id>/status")
@admin_required
def patch_status(spot_id: str):
    """PATCH /api/admin/spots/{id}/status：上下架，返回 {id, status}。"""
    number = path_id(spot_id)
    if not spot_repo.get_any(number):
        raise BizError(404, "景点不存在")
    data = json_body()
    status = _choice(data.get("status"), "status", {0, 1}, 1)
    spot_repo.set_status(number, status)
    return ok({"id": number, "status": status})


@admin_spots_bp.patch("/admin/spots/<spot_id>/sort")
@admin_required
def patch_sort(spot_id: str):
    """PATCH /api/admin/spots/{id}/sort：改排序值，返回 {id, sort_order}。"""
    number = path_id(spot_id)
    if not spot_repo.get_any(number):
        raise BizError(404, "景点不存在")
    data = json_body()
    sort_order = _choice_int(data.get("sort_order"), "sort_order", 0)
    spot_repo.set_sort(number, sort_order)
    return ok({"id": number, "sort_order": sort_order})


@admin_spots_bp.post("/admin/upload")
@admin_required
def upload_image():
    """POST /api/admin/upload：上传一张图，返回 {url, filename, size}。

    四道关：空文件 400、超限 413、扩展名不符 415、文件头不符（伪造）415。
    """
    return ok(save_image(request.files.get("file")))
