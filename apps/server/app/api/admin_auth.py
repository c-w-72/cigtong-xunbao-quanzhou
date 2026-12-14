"""管理端认证接口：登录、当前管理员、退出、修改密码。

分层位置：api 层；路由前缀由应用工厂加 /api，实际地址是 /api/admin/...
依赖方向：api → auth / repositories.admins / utils / errors / response。
关键约束：
- 密码只存 Werkzeug 哈希，不存明文；登录成功才更新 last_login_time。
- 除登录外都挂 @admin_required，未登录或凭证失效统一 401。
- 退出是客户端丢弃 token 的约定动作，服务端不维护会话；要让 token 立刻失效就停用账号。
"""

from __future__ import annotations

import re

from flask import Blueprint, g
from werkzeug.security import check_password_hash, generate_password_hash

from ..auth import admin_required, create_token
from ..errors import BizError
from ..repositories import admins
from ..response import ok
from ..utils import json_body, require_fields

admin_auth_bp = Blueprint("admin_auth", __name__)


def _password(value: str, field: str) -> str:
    """校验新密码规则（8—64 位，至少一个字母和一个数字）；不合规抛 BizError(400)。

    errors 里带 field，前端可以定位到具体输入框。
    """
    text = (value or "").strip()
    if not 8 <= len(text) <= 64:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "密码需 8—64 位"}])
    if not re.search(r"[A-Za-z]", text) or not re.search(r"\d", text):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "密码需同时包含字母和数字"}],
        )
    return text


@admin_auth_bp.post("/admin/login")
def login():
    """POST /api/admin/login：校验 username / password 并签发 JWT。

    成功返回 {token, token_type, expires_in, admin}；admin 只含 id、username、name、status。
    用户名或密码错误、账号停用都返回 401。副作用：更新 last_login_time。
    """
    data = json_body()
    require_fields(data, ["username", "password"])
    admin = admins.get_by_username(str(data["username"]).strip(), with_hash=True)
    # 用户不存在和密码错误共用一条文案，避免暴露哪些用户名存在
    if not admin or not check_password_hash(admin["password_hash"], str(data["password"])):
        raise BizError(401, "用户名或密码错误")
    if admin["status"] != 1:
        raise BizError(401, "管理员账号已停用")
    token, expires_in = create_token(admin)
    # 登录成功后才记录时间；这是独立的写操作，会立即提交
    admins.touch_login(admin["id"])
    return ok(
        {
            "token": token,
            "token_type": "Bearer",
            "expires_in": expires_in,
            "admin": {
                key: admin[key] for key in ("id", "username", "name", "status")
            },
        }
    )


@admin_auth_bp.get("/admin/me")
@admin_required
def me():
    """GET /api/admin/me：返回当前管理员信息（已去掉 password_hash）。"""
    return ok(g.admin)


@admin_auth_bp.post("/admin/logout")
@admin_required
def logout():
    """POST /api/admin/logout：无状态退出的确认接口，返回 {logged_out: true}。

    服务端不保存会话，也不吊销 token；客户端收到后自行删除本地 token 即可。
    """
    return ok({"logged_out": True})


@admin_auth_bp.put("/admin/me/password")
@admin_required
def change_password():
    """PUT /api/admin/me/password：先验当前密码，再校验并写入新密码哈希。

    成功返回 {changed: true}；当前密码不正确或新密码不合规返回 400。
    副作用：更新 admin.password_hash，不会让已签发的 token 自动失效。
    """
    data = json_body()
    require_fields(data, ["current_password", "new_password"])
    admin = admins.get_by_id(g.admin["id"], with_hash=True)
    if not check_password_hash(admin["password_hash"], str(data["current_password"])):
        raise BizError(400, "当前密码不正确")
    new_password = _password(str(data["new_password"]), "new_password")
    admins.set_password(admin["id"], generate_password_hash(new_password))
    return ok({"changed": True})
