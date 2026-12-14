"""管理端用户接口：列表与启停。

分层位置：api 层；数据在 repositories.users。
依赖方向：api → auth / repositories.users / utils。
关键约束：
- 列表返回脱敏 device_id，绝不下发原始设备号；
- PATCH 只认 status=0/1；停用后该设备写操作立即 403，读接口不受影响。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import users
from ..response import ok, page_data
from ..utils import json_body, page_args, path_id

admin_users_bp = Blueprint("admin_users", __name__)


@admin_users_bp.get("/admin/users")
@admin_required
def list_users():
    """GET /api/admin/users：分页用户列表，支持 keyword 与 status 过滤。"""
    page, page_size = page_args()
    status_arg = request.args.get("status", "").strip()
    status: int | None = None
    if status_arg != "":
        if status_arg not in {"0", "1"}:
            raise BizError(400, "参数错误", errors=[{"field": "status", "message": "只能是 0 或 1"}])
        status = int(status_arg)

    items, total = users.list_users(
        page,
        page_size,
        keyword=request.args.get("keyword", "").strip(),
        status=status,
    )
    return ok(page_data(items, page, page_size, total))


@admin_users_bp.patch("/admin/users/<user_id>/status")
@admin_required
def patch_user_status(user_id: str):
    """PATCH /api/admin/users/{id}/status：启用/停用，返回 {id, status}。"""
    number = path_id(user_id)
    if not users.get_by_id(number):
        raise BizError(404, "用户不存在")

    data = json_body()
    raw = data.get("status")
    try:
        status = int(raw)
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "status", "message": "必须是整数"}]) from exc
    if status not in {0, 1}:
        raise BizError(400, "参数错误", errors=[{"field": "status", "message": "只能是 0 或 1"}])

    users.set_status(number, status)
    return ok({"id": number, "status": status})
