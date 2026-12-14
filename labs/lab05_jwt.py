"""动手实验 05：JWT 令牌——三段点分、payload 只是编码不是加密、改一个字就验签失败。

先猜一猜：
    别人拿到你的 JWT，不用密钥能看到里面的 username 和 sub 吗？能把它改成别的账号骗过后端吗？

怎么跑（项目根目录）：
    uv run python labs/lab05_jwt.py

试着改坏它：
    把 SECRET 改成另一个字符串再 decode 正常 token，体验“重启后端换了 JWT_SECRET 导致全员 401”。

回到项目：apps/server/app/auth.py 的 create_token 与 @admin_required（见 docs/02-开发实战指南.md 第 1 节与第 4.2 节）。
"""

import base64
import json
from datetime import datetime, timedelta, timezone

import jwt

SECRET = "dev-only-change-me-32-bytes-minimum"


def b64_preview(segment: str) -> str:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding).decode("utf-8")


def make_token(*, minutes: int = 60) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": "1", "username": "admin", "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, SECRET, algorithm="HS256")


def main() -> None:
    token = make_token()
    header, payload, signature = token.split(".")
    print("完整 token：\n ", token, "\n")
    print("第一段 header：", b64_preview(header))
    print("第二段 payload：", b64_preview(payload))
    print("第三段 signature：", signature[:16], "…（用密钥算出的防篡改签名）")
    print("→ payload 谁都能 Base64 解开，绝对不能把密码或密钥塞进 JWT！\n")

    print("正常校验：", jwt.decode(token, SECRET, algorithms=["HS256"])["username"], "\n")

    claims = json.loads(b64_preview(payload))
    claims["username"] = "other"
    tampered_payload = base64.urlsafe_b64encode(
        json.dumps(claims, separators=(",", ":")).encode()
    ).rstrip(b"=").decode("ascii")
    try:
        jwt.decode(f"{header}.{tampered_payload}.{signature}", SECRET, algorithms=["HS256"])
    except jwt.InvalidSignatureError:
        print("篡改 payload 保留原签名：InvalidSignature → 后端必须回 401")

    try:
        jwt.decode(make_token(minutes=-1), SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        print("过期 token：ExpiredSignature → 后端必须回 401")

    print("\n结论：签名无效、token 过期、账号被停用，后端都回 401；前端拦截器统一清登录态回登录页。")


if __name__ == "__main__":
    main()
