"""管理员 JWT 与鉴权装饰器。

分层位置：api 层调用这里的装饰器，本模块再调用 repositories.admins 取管理员。
依赖方向：api → auth → repositories / config / errors。
关键约束：
- token 用 HS256，密钥与有效期来自 settings；生产环境必须替换默认密钥。
- 签名和过期校验通过后仍要回查数据库，确认管理员存在且 status=1，停用账号立即失效。
- 鉴权失败统一抛 BizError(401)，由 errors.py 转成统一响应。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import g, request

from .config import settings
from .errors import BizError
from .repositories import admins, users

UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.I,
)


def create_token(admin: dict) -> tuple[str, int]:
    """为管理员签发 JWT，返回 (token, expires_in_seconds)。

    payload 的 sub 存管理员 id；iat/exp 用 UTC，避免服务器时区影响过期判断。
    """
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=settings.jwt_expires_hours)
    payload = {
        "sub": str(admin["id"]),
        "username": admin["username"],
        "iat": now,
        "exp": expires,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256"), settings.jwt_expires_hours * 3600


def admin_required(fn):
    """装饰器：校验 Authorization: Bearer <token>，成功后把管理员行放进 g.admin。

    参数与返回沿用被装饰视图。缺少 token、签名错误、已过期、账号不存在或停用
    都抛 BizError(401)，不会进入视图函数。
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            raise BizError(401, "未登录或登录已失效")
        # 去掉 "Bearer " 前缀（7 个字符）；再去空白，避免复制 token 时带上换行
        token = header[7:].strip()
        try:
            payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError as exc:
            raise BizError(401, "登录已过期，请重新登录") from exc
        except jwt.InvalidTokenError as exc:
            raise BizError(401, "登录凭证无效") from exc
        try:
            admin_id = int(payload.get("sub", "0"))
        except (TypeError, ValueError) as exc:
            raise BizError(401, "登录凭证无效") from exc
        # token 有效不代表账号还有效；每次请求回查 status，停用后旧 token 立刻失效
        admin = admins.get_by_id(admin_id)
        if not admin or admin["status"] != 1:
            raise BizError(401, "管理员不存在或已停用")
        g.admin = admin
        result = fn(*args, **kwargs)
        # v1.8 审计：所有成功的后台写操作自动记录操作者/方法/路径（不记录请求体，避免泄密）
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path.startswith("/api/admin/"):
            try:
                from .repositories import admin_audit

                status_code = int(getattr(result, "status_code", 200) or 200)
                admin_audit.record(
                    admin_id=int(admin["id"]),
                    admin_name=str(admin.get("name") or admin.get("username") or ""),
                    action=request.method,
                    path=request.path,
                    status_code=status_code,
                )
            except Exception:  # noqa: BLE001 - 审计失败不影响主流程
                pass
        return result

    return wrapper


def current_admin() -> dict:
    """取当前请求已认证的管理员；没经过 admin_required 时抛 BizError(401)。"""
    admin = getattr(g, "admin", None)
    if not admin:
        raise BizError(401, "未登录")
    return admin


def device_required(*, write: bool = False):
    """装饰器：校验 X-Device-Id，首次访问自动建 user，写操作前拦停用账号。

    参数 write=True 用于改资料、收藏、打卡、AI 对话：停用用户返回 403；
    读接口保持 write=False，停用用户仍可浏览。成功后把用户行放进 g.user。
    """

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            device_id = (request.headers.get("X-Device-Id") or "").strip()
            if not UUID_RE.match(device_id):
                raise BizError(400, "缺少或非法的设备标识 X-Device-Id")
            # 首次并发访问同一新设备时，仓储层用 INSERT IGNORE 再 SELECT，避免 1062 冲突
            user = users.get_or_create_by_device(device_id.lower())
            if write and user["status"] != 1:
                raise BizError(403, "账号已被停用")
            g.user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def current_user() -> dict:
    """取当前请求已识别的设备用户；没经过 device_required 时抛 BizError(401)。"""
    user = getattr(g, "user", None)
    if not user:
        raise BizError(401, "未识别设备身份")
    return user
