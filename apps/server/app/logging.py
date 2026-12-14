"""请求日志与敏感信息脱敏。

分层位置：基础设施层，由应用工厂注册。
依赖方向：config → logging；不感知业务。
关键约束：
- 每个请求分配或透传 X-Request-Id，方便把前端报错和后端日志对上。
- 日志中出现 Authorization、password、api_key、secret 的常见键值形态会被替换成 ***；
  这只是兜底，不要主动把密钥写进日志。
- 访问日志在 after_request 记录耗时与状态码，并把 X-Request-Id 回写响应头。
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from typing import Any

from flask import Flask, g, request

from .config import settings

# 兜住日志里常见的 key=value / key: value 形态，替换时保留字段名
_SENSITIVE_PATTERNS = (
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;]+"),
    re.compile(r"(?i)(password\s*[:=]\s*)[^\s,;]+"),
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)[^\s,;]+"),
    re.compile(r"(?i)(secret\s*[:=]\s*)[^\s,;]+"),
)


def mask_sensitive(value: Any) -> str:
    """把日志文本里的常见敏感字段替换成 ***，返回脱敏后的字符串。

    只覆盖上面几种键值形态；自定义日志格式或 JSON 里的密钥仍需调用方自己避免。
    """
    text = "" if value is None else str(value)
    for pattern in _SENSITIVE_PATTERNS:
        text = pattern.sub(r"\1***", text)
    return text


def configure_logging(app: Flask) -> None:
    """按 LOG_LEVEL 配置根日志和 app.logger；统一时间、级别、logger 名与消息格式。"""
    level = getattr(logging, settings.log_level, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    app.logger.setLevel(level)


def register_request_logging(app: Flask) -> None:
    """注册 before/after_request：生成 request_id、计时、记录访问日志并回写响应头。"""

    @app.before_request
    def _before_request():
        # 前端或网关带了 X-Request-Id 就沿用，没有就生成，保证一次请求一个 id
        g.request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex
        g.request_started = time.perf_counter()

    @app.after_request
    def _after_request(response):
        started = getattr(g, "request_started", None)
        elapsed_ms = int((time.perf_counter() - started) * 1000) if started else 0
        app.logger.info(
            "%s %s %sms status=%s request_id=%s",
            request.method,
            request.path,
            elapsed_ms,
            response.status_code,
            getattr(g, "request_id", "-"),
        )
        response.headers["X-Request-Id"] = getattr(g, "request_id", "-")
        return response


def client_ip() -> str:
    """取客户端 IP，优先 X-Forwarded-For 第一段。

    该请求头可以被伪造，只适合写日志，不要拿它做鉴权或限流依据。
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or ""
