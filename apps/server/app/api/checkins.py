"""打卡接口：GPS 盖章与我的打卡记录。

分层位置：api 层；距离计算在 geo.haversine_m，落库在 repositories.checkins。
依赖方向：api → auth / geo / config / repositories。
关键约束：
- 只接受 {spot_id, lat, lng}，请示体里传的 distance/radius 一律忽略（防伪造）；
- 半径读 settings.checkin_radius_m，不在代码里写死，改 .env 重启即生效；
- 超半径 400，文案给出实际距离与半径，data 里同时给结构化字段；
- 停用用户 403，景点下架/不存在 404。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import current_user, device_required
from ..config import settings
from ..errors import BizError
from ..geo import haversine_m, valid_lat, valid_lng
from ..repositories import checkins as checkin_repo
from ..repositories import spots as spot_repo
from ..response import ok, page_data
from ..upload import save_image
from ..utils import json_body, page_args

checkins_bp = Blueprint("checkins", __name__)


def _coordinate(data: dict, field: str, validator) -> float:
    """取经纬度并校验范围；缺失、非数字、越界都抛 400。"""
    raw = data.get(field)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "必须是数字"}]) from exc
    if not validator(value):
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "超出合法范围"}])
    return value


@checkins_bp.post("/checkins")
@device_required(write=True)
def create_checkin():
    """POST /api/checkins：在半径内盖章，返回 {id, spot_id, distance_m, radius_m}。

    距离与半径都由服务端算好后落库；前端传什么 distance 都不采信。
    """
    data = json_body()
    try:
        spot_id = int(data.get("spot_id"))
    except (TypeError, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
        ) from exc

    spot = spot_repo.get_published(spot_id)
    if not spot:
        raise BizError(404, "景点不存在或已下架")

    lat = _coordinate(data, "lat", valid_lat)
    lng = _coordinate(data, "lng", valid_lng)
    note = str(data.get("note") or "").strip()
    if len(note) > 500:
        raise BizError(400, "参数错误", errors=[{"field": "note", "message": "观察笔记不能超过 500 个字符"}])
    photo = str(data.get("photo") or "").strip()
    if photo and (
        len(photo) > 255 or not photo.startswith("/uploads/") or ".." in photo
    ):
        raise BizError(400, "参数错误", errors=[{"field": "photo", "message": "照片地址不合法，请重新上传"}])

    # 纬度在前，顺序写错会算出几十公里甚至 NaN，测试专门盯这条
    distance = haversine_m(lat, lng, spot["lat"], spot["lng"])
    radius = settings.checkin_radius_m
    if distance > radius:
        raise BizError(
            400,
            f"距离景点 {distance} 米，超出打卡半径 {radius} 米",
            data={"distance_m": distance, "radius_m": radius, "within_radius": False},
        )

    checkin_id = checkin_repo.create(
        current_user()["id"], spot_id, lat, lng, distance, radius, note, photo
    )
    return ok(
        {
            "id": checkin_id,
            "spot_id": spot_id,
            "distance_m": distance,
            "radius_m": radius,
            "note": note,
            "photo": photo,
        }
    )


@checkins_bp.post("/checkins/photo")
@device_required(write=True)
def upload_checkin_photo():
    """打卡观察照片上传：复用四道关（空/超限/扩展名/文件头），返回 /uploads 相对地址。"""
    file = request.files.get("file")
    saved = save_image(file)
    return ok({"url": saved["url"], "filename": saved["filename"], "size": saved["size"]})


@checkins_bp.get("/checkins/mine")
@device_required()
def list_my_checkins():
    """GET /api/checkins/mine：我的打卡分页，时间倒序，附景点名。"""
    page, page_size = page_args()
    items, total = checkin_repo.list_mine(current_user()["id"], page, page_size)
    return ok(page_data(items, page, page_size, total))
