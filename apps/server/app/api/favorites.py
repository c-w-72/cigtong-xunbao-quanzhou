"""收藏接口：列表、收藏、取消、状态查询。

分层位置：api 层；设备身份来自 auth.device_required，数据在 repositories.favorites。
依赖方向：api → auth / repositories.spots / repositories.favorites / utils。
关键约束：
- 收藏与取消都幂等：重复收藏仍成功且库内只有 1 行，取消未收藏也成功；
- 只能收藏存在且上架的景点，下架/不存在给 404；
- 停用用户读列表 200，写操作 403。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import current_user, device_required
from ..errors import BizError
from ..repositories import favorites as fav_repo
from ..repositories import spots as spot_repo
from ..response import ok
from ..utils import json_body

favorites_bp = Blueprint("favorites", __name__)


def _spot_id_from_body() -> int:
    """从请求体取 spot_id 并校验为正整数。"""
    data = json_body()
    try:
        spot_id = int(data.get("spot_id"))
    except (TypeError, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
        ) from exc
    if spot_id <= 0:
        raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "必须是正整数"}])
    return spot_id


@favorites_bp.get("/favorites")
@device_required()
def list_favorites():
    """GET /api/favorites：我收藏的景点列表（时间倒序）。"""
    items = fav_repo.list_by_user(current_user()["id"])
    return ok({"list": items, "total": len(items)})


@favorites_bp.post("/favorites")
@device_required(write=True)
def add_favorite():
    """POST /api/favorites：收藏景点，返回 {favorited: true, spot_id}；重复收藏同样成功。"""
    spot_id = _spot_id_from_body()
    if not spot_repo.is_published(spot_id):
        raise BizError(404, "景点不存在或已下架")

    fav_repo.add(current_user()["id"], spot_id)
    return ok({"favorited": True, "spot_id": spot_id})


@favorites_bp.delete("/favorites/<spot_id>")
@device_required(write=True)
def remove_favorite(spot_id: str):
    """DELETE /api/favorites/{spot_id}：取消收藏，删 0 行也算成功。"""
    try:
        number = int(spot_id)
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]) from exc
    fav_repo.remove(current_user()["id"], number)
    return ok({"favorited": False, "spot_id": number})


@favorites_bp.get("/favorites/status")
@device_required()
def favorite_status():
    """GET /api/favorites/status?spot_id=：查询单个景点是否已收藏。"""
    raw = request.args.get("spot_id", "").strip()
    try:
        spot_id = int(raw)
    except (TypeError, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
        ) from exc
    return ok({"spot_id": spot_id, "favorited": fav_repo.exists(current_user()["id"], spot_id)})
