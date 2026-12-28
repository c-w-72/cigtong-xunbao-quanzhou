"""学生（设备）身份接口：读取与修改自己的资料。

分层位置：api 层；用 auth.device_required 识别设备，写操作带 write=True。
依赖方向：api → auth / repositories.users / utils / errors / response。
关键约束：
- 首次访问自动建用户，返回里 device_id 已脱敏；
- PUT 只接受 nickname / avatar，**绝不接受 status**，防止学生自己解封；
- 停用用户读取仍 200，改资料 403。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import current_user, device_required
from ..db import execute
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


@me_bp.get("/me/bind-code")
@device_required()
def get_bind_code():
    """GET /api/me/bind-code：生成/读取跨设备档案绑定码（8 位，不含易混字符）。"""
    user = current_user()
    return ok({"code": users.ensure_bind_code(user["id"]), "expires": "长期有效，可随时重新查看"})


@me_bp.post("/me/bind")
@device_required(write=True)
def bind_existing_profile():
    """POST /api/me/bind：这台设备输入另一台设备的绑定码，继承同一份学习档案。

    为避免静默丢数据：当前设备已有学习记录时返回 409，请继续用原设备或在“我的研学”清理数据后再绑定。
    """
    data = json_body()
    code = str(data.get("code") or "").strip().upper()
    if not code:
        raise BizError(400, "参数错误", errors=[{"field": "code", "message": "请输入绑定码"}])
    target = users.find_by_bind_code(code)
    if not target:
        raise BizError(404, "绑定码不存在或已失效，请在原设备的「我的研学」查看最新绑定码")
    user = current_user()
    if target["id"] == user["id"]:
        return ok({**users.public_view(target), "bound": True, "already": True})
    if users.count_activity(user["id"]) > 0:
        raise BizError(
            409,
            "这台设备上已有学习记录，为避免丢失无法直接绑定；请先清理本机记录，或继续使用原设备",
        )
    device_id = (request.headers.get("X-Device-Id") or "").strip().lower()
    users.bind_device_to_user(device_id, user["id"], target["id"])
    return ok({**users.public_view(target), "bound": True, "already": False})


@me_bp.post("/me/detach")
@device_required(write=True)
def detach_profile():
    """POST /api/me/detach：当前设备切换为一个全新空档案；原档案可凭绑定码在其他设备找回。"""
    user = current_user()
    device_id = (request.headers.get("X-Device-Id") or "").strip().lower()
    fresh = users.detach_device_to_new_user(device_id, user["id"])
    return ok({**users.public_view(fresh), "detached": True})


@me_bp.post("/me/clear-learning-data")
@device_required(write=True)
def clear_learning_data():
    """POST /api/me/clear-learning-data：清除当前档案的打卡/收藏/小测/对话/任务关系等学习数据。"""
    user = current_user()
    user_id = user["id"]
    deleted = {}
    deleted["note_feedback"] = execute(
        "DELETE FROM note_feedback WHERE author_type = 'student' AND author_id = %s", (user_id,)
    )
    deleted["study_share"] = execute(
        "DELETE FROM study_share WHERE scope = 'personal' AND owner_id = %s", (user_id,)
    )
    deleted["study_report_feedback"] = execute(
        "DELETE FROM study_report_feedback WHERE scope = 'personal' AND owner_id = %s", (user_id,)
    )
    deleted["quiz_attempt"] = execute("DELETE FROM quiz_attempt WHERE user_id = %s", (user_id,))
    deleted["chat_log"] = execute("DELETE FROM chat_log WHERE user_id = %s", (user_id,))
    deleted["favorite"] = execute("DELETE FROM favorite WHERE user_id = %s", (user_id,))
    deleted["checkin"] = execute("DELETE FROM checkin WHERE user_id = %s", (user_id,))
    deleted["study_task_member"] = execute(
        "DELETE FROM study_task_member WHERE user_id = %s", (user_id,)
    )
    return ok({"cleared": True, "deleted": deleted})
