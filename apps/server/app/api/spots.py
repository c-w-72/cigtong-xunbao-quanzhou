"""公开景点接口：列表、详情、讲解词。

分层位置：api 层；只做参数校验与「查不到就 404」的翻译，SQL 全部在 repositories.spots。
依赖方向：api → repositories / response / utils / errors；不需要管理员鉴权。
关键约束：
- 三个接口都只暴露上架景点（status=1），下架与不存在对外表现一致，都是 404。
- 分页参数非法统一 400，errors 里带字段名，前端可直接定位到出错的筛选框。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..errors import BizError
from ..repositories import spots as spot_repo
from ..response import ok, page_data
from ..utils import page_args, path_id

spots_bp = Blueprint("spots", __name__)


@spots_bp.get("/spots")
def list_spots():
    """GET /api/spots：上架景点分页列表。

    查询参数：page、page_size（1—100）、keyword、district、category、recommend（0/1）。
    返回：{list, page, page_size, total}；参数非法 400。
    """
    page, page_size = page_args()
    recommend_arg = request.args.get("recommend", "").strip()
    recommend: int | None = None
    if recommend_arg != "":
        if recommend_arg not in {"0", "1"}:
            raise BizError(400, "参数错误", errors=[{"field": "recommend", "message": "只能是 0 或 1"}])
        recommend = int(recommend_arg)

    items, total = spot_repo.list_published(
        page,
        page_size,
        keyword=request.args.get("keyword", "").strip(),
        district=request.args.get("district", "").strip(),
        category=request.args.get("category", "").strip(),
        recommend=recommend,
    )
    return ok(page_data(items, page, page_size, total))


@spots_bp.get("/spots/<spot_id>")
def get_spot(spot_id: str):
    """GET /api/spots/{id}：景点详情，附全部讲解词与当前设备的收藏状态。

    请求头 X-Device-Id 可选；带了就查收藏，查不到按未收藏处理，不影响详情返回。
    返回：景点字段 + guides + is_favorite；不存在或已下架 404。
    """
    spot = spot_repo.get_published(path_id(spot_id))
    if not spot:
        raise BizError(404, "景点不存在或已下架")

    device_id = (request.headers.get("X-Device-Id") or "").strip()
    spot["guides"] = spot_repo.list_guides_all(spot["id"])
    spot["is_favorite"] = spot_repo.is_favorite(spot["id"], device_id) if device_id else False
    return ok(spot)


@spots_bp.get("/spots/<spot_id>/guides")
def list_spot_guides(spot_id: str):
    """GET /api/spots/{id}/guides：某景点的讲解词分页。

    无讲解词返回 200 + 空列表（区别于景点不存在的 404）。
    """
    number = path_id(spot_id)
    if not spot_repo.is_published(number):
        raise BizError(404, "景点不存在或已下架")

    page, page_size = page_args()
    items, total = spot_repo.list_guides(number, page, page_size)
    return ok(page_data(items, page, page_size, total))
