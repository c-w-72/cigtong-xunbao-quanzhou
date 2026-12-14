"""管理端讲解词接口（任务二）。

分层位置：api 层；SQL 在 repositories.spots，鉴权用 auth.admin_required。
依赖方向：api → auth / repositories / utils / errors / response。
关键约束：
- 列表必须带 spot_name，前端表格才不用再逐行查景点；
- 新增/编辑引用了不存在的景点 → 404（不是 400，便于前端区分「填错」与「对象没了」）；
- 缺 title/content/spot_id → 400，errors 带字段名。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import spots as spot_repo
from ..response import ok, page_data
from ..utils import int_arg, json_body, page_args, path_id, require_fields

admin_guides_bp = Blueprint("admin_guides", __name__)

REQUIRED_FIELDS = ["spot_id", "title", "content"]


def _guide_payload(data: dict) -> dict:
    """校验讲解词请求体：必填三项、长度上限、spot_id 对应的景点必须存在。"""
    require_fields(data, REQUIRED_FIELDS)

    try:
        spot_id = int(data["spot_id"])
    except (TypeError, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
        ) from exc
    if not spot_repo.spot_exists(spot_id):
        raise BizError(404, "景点不存在")

    title = str(data["title"]).strip()
    content = str(data["content"]).strip()
    source = str(data.get("source") or "").strip()
    if len(title) > 150:
        raise BizError(400, "参数错误", errors=[{"field": "title", "message": "不能超过 150 个字符"}])
    if len(source) > 255:
        raise BizError(
            400, "参数错误", errors=[{"field": "source", "message": "不能超过 255 个字符"}]
        )

    sort_order = data.get("sort_order")
    if sort_order in (None, ""):
        sort_order = 0
    else:
        try:
            sort_order = int(sort_order)
        except (TypeError, ValueError) as exc:
            raise BizError(
                400, "参数错误", errors=[{"field": "sort_order", "message": "必须是整数"}]
            ) from exc

    return {
        "spot_id": spot_id,
        "title": title,
        "content": content,
        "source": source,
        "sort_order": sort_order,
    }


@admin_guides_bp.get("/admin/guides")
@admin_required
def list_guides():
    """GET /api/admin/guides：讲解词分页列表，支持 spot_id 与 keyword 过滤。"""
    page, page_size = page_args()
    spot_id: int | None = None
    spot_arg = request.args.get("spot_id", "").strip()
    if spot_arg != "":
        spot_id = int_arg("spot_id", 0, minimum=1)
        if not spot_repo.spot_exists(spot_id):
            raise BizError(404, "景点不存在")

    items, total = spot_repo.list_guides_admin(
        page,
        page_size,
        spot_id=spot_id,
        keyword=request.args.get("keyword", "").strip(),
    )
    return ok(page_data(items, page, page_size, total))


@admin_guides_bp.post("/admin/guides")
@admin_required
def create_guide():
    """POST /api/admin/guides：新增讲解词，返回 {id}。"""
    guide_id = spot_repo.create_guide(_guide_payload(json_body()))
    return ok({"id": guide_id})


@admin_guides_bp.put("/admin/guides/<guide_id>")
@admin_required
def update_guide(guide_id: str):
    """PUT /api/admin/guides/{id}：整行更新，返回 {id}；不存在 404。"""
    number = path_id(guide_id)
    if not spot_repo.get_guide(number):
        raise BizError(404, "讲解词不存在")
    spot_repo.update_guide(number, _guide_payload(json_body()))
    return ok({"id": number})


@admin_guides_bp.delete("/admin/guides/<guide_id>")
@admin_required
def delete_guide(guide_id: str):
    """DELETE /api/admin/guides/{id}：删除讲解词，返回 {deleted: true}；不存在 404。"""
    number = path_id(guide_id)
    if not spot_repo.get_guide(number):
        raise BizError(404, "讲解词不存在")
    spot_repo.delete_guide(number)
    return ok({"deleted": True})
