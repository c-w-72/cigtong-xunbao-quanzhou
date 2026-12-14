"""统一业务异常与 Flask 错误处理。

分层位置：基础设施层；api、auth、repositories 都可以抛 BizError。
依赖方向：errors → response，不能反向导入 api。
关键约束：
- BizError.code 直接作为 HTTP 状态码，响应体仍是 {code, message, data, errors?}。
- 未知异常统一变 500，堆栈只进日志，不返回给前端。
- 413 / 415 单独处理，方便上传接口按状态码分支。
"""

from __future__ import annotations

from typing import Any

from flask import Flask
from werkzeug.exceptions import (
    HTTPException,
    RequestEntityTooLarge,
    UnsupportedMediaType,
)

from .response import fail


class BizError(Exception):
    """业务异常：code 直接当 HTTP 状态码，message 给用户看，errors 用于字段级提示。

    继承 Exception，交给 register_error_handlers 统一序列化；不要在视图里自己
    try/except 成响应，否则错误格式会逐渐分叉。
    """

    def __init__(
        self,
        code: int,
        message: str,
        data: Any = None,
        errors: list[dict] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data
        self.errors = errors


def register_error_handlers(app: Flask) -> None:
    """把业务异常和常见 HTTP 异常映射到统一响应。

    副作用：向 app 注册多个 errorhandler。注册顺序上具体异常在前、Exception 兜底在后。
    """

    @app.errorhandler(BizError)
    def handle_biz_error(exc: BizError):
        """把 BizError 原样转成统一失败响应，HTTP 状态码用 exc.code。"""
        return fail(exc.code, exc.message, exc.data, exc.errors)

    @app.errorhandler(RequestEntityTooLarge)
    def handle_too_large(_exc):
        """请求体超过 MAX_CONTENT_LENGTH 时固定返回 413，提示文件过大。"""
        return fail(413, "文件超过大小限制")

    @app.errorhandler(UnsupportedMediaType)
    def handle_unsupported(_exc):
        """请求的 Content-Type 不被接受时固定返回 415。"""
        return fail(415, "文件类型不支持")

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException):
        """处理 404/405 等框架异常；description 是英文，这里映射成可展示的中文。"""
        messages = {
            400: "请求格式错误",
            401: "未登录或登录已失效",
            403: "无权限",
            404: "资源不存在",
            405: "请求方法不允许",
            413: "文件超过大小限制",
            415: "文件类型不支持",
        }
        code = exc.code or 500
        return fail(code, messages.get(code, exc.description or "请求失败"))

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception):
        """兜底未知异常：日志保留堆栈，响应只给通用 500，避免泄露实现细节。"""
        app.logger.exception("Unhandled error: %s", exc)
        return fail(500, "服务器内部错误")
