"""学生（设备）身份接口：读取与修改自己的资料。

分层位置：api 层；用 auth.device_required 识别设备，写操作带 write=True。
依赖方向：api → auth / repositories.users / utils / errors / response。
关键约束：
- 首次访问自动建用户，返回里 device_id 已脱敏；
- PUT 只接受 nickname / avatar，**绝不接受 status**，防止学生自己解封；
- 停用用户读取仍 200，改资料 403。
"""

from __future__ import annotations

from flask import Blueprint

from ..auth import current_user, device_required
from ..errors import BizError
from ..repositories import users
from ..response import ok
from ..utils import json_body

me_bp = Blueprint("me", __name__)


@me_bp.get("/me")
@device_required()
def get_me():
    """GET /api/me：取（或首次创建）当前设备用户。"""
    return ok(users.public_view(current_user()))


@me_bp.put("/me")
@device_required(write=True)
def update_me():
    """PUT /api/me：改昵称/头像，返回更新后的资料。

    nickname 限 1—50 字；avatar 限 255 字。只认这两个字段，多余字段一律忽略。
    """
    data = json_body()
    fields: dict[str, str] = {}

    if "nickname" in data:
        nickname = str(data.get("nickname") or "").strip()
        if not 1 <= len(nickname) <= 50:
            raise BizError(
                400, "参数错误", errors=[{"field": "nickname", "message": "需 1—50 个字符"}]
            )
        fields["nickname"] = nickname

    if "avatar" in data:
        avatar = str(data.get("avatar") or "").strip()
        if len(avatar) > 255:
            raise BizError(
                400, "参数错误", errors=[{"field": "avatar", "message": "不能超过 255 个字符"}]
            )
        fields["avatar"] = avatar

    if not fields:
        raise BizError(400, "参数错误", errors=[{"field": "nickname", "message": "至少提供昵称或头像"}])

    user = current_user()
    users.update_profile(user["id"], fields)
    return ok(users.public_view(users.get_or_create_by_device(user["device_id"])))
