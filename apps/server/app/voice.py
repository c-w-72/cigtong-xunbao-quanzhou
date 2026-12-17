"""科大讯飞语音能力：TTS 语音合成与 ASR 语音听写（WebAPI 直连）。

分层位置：基础设施层（网关），被 api/voice 调用；不接触 Flask 请求对象。
依赖方向：voice → config / errors；api → voice / auth / response。
关键约束：
- 讯飞 APPID / APIKey / APISecret 只从 settings（服务端 .env）读取，绝不返回给前端；
- WebSocket 鉴权按官方规则用 hmac-sha256 签名（host + date + request-line）；
- TTS 单次文本 ≤ MAX_TTS_CHARS（UTF-8 ≤ 6000 字节，低于讯飞 8000 字节上限），返回 mp3；
- ASR 接收 16k、16bit、单声道 raw PCM（H5 录音端重采样后上传），最长 20 秒；
- 出错只记录脱敏摘要，不把密钥或上游原文回给前端；
- 限流在进程内存里（单机答辩够用），多进程部署需换 Redis。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import ssl
import threading
import time
from collections import defaultdict, deque
from email.utils import formatdate
from urllib.parse import urlencode, urlparse

import websocket

from .config import settings
from .errors import BizError

logger = logging.getLogger(__name__)

TTS_RATE_LIMIT = 30
ASR_RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60
MAX_TTS_CHARS = 2000
MAX_ASR_BYTES = 16000 * 2 * 20  # 20 秒 PCM16 单声道
MIN_ASR_BYTES = 1600 * 2  # 至少 0.1 秒
ASR_FRAME_BYTES = 1280  # 官方建议：40ms、1280B 一帧
ASR_FRAME_INTERVAL = 0.04

_lock = threading.Lock()
_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


class VoiceError(Exception):
    """讯飞上游异常；消息已脱敏，api 层统一转成 502。"""


def _tts_credentials() -> tuple[str, str, str]:
    """TTS 凭据：服务级 key/secret 优先，否则退回应用级共用。"""
    return (
        settings.xf_app_id,
        settings.xf_tts_api_key or settings.xf_api_key,
        settings.xf_tts_api_secret or settings.xf_api_secret,
    )


def _asr_credentials() -> tuple[str, str, str]:
    """ASR 凭据：服务级 key/secret 优先，否则退回应用级共用。"""
    return (
        settings.xf_app_id,
        settings.xf_asr_api_key or settings.xf_api_key,
        settings.xf_asr_api_secret or settings.xf_api_secret,
    )


def tts_configured() -> bool:
    """TTS 凭据是否齐全。"""
    return all(_tts_credentials())


def asr_configured() -> bool:
    """ASR 凭据是否齐全。"""
    return all(_asr_credentials())


def _sanitize(message: str) -> str:
    """去掉可能出现的密钥，并截断到 200 字。"""
    text = str(message)
    for value in (
        settings.xf_api_key,
        settings.xf_tts_api_key,
        settings.xf_asr_api_key,
        settings.xf_api_secret,
        settings.xf_tts_api_secret,
        settings.xf_asr_api_secret,
    ):
        if value:
            text = text.replace(value, "***")
    return text[:200]


def _check_rate_limit(device_id: str, kind: str, limit: int) -> None:
    now = time.monotonic()
    with _lock:
        bucket = _hits[(kind, device_id)]
        while bucket and now - bucket[0] > RATE_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= limit:
            raise BizError(429, "语音请求太频繁了，稍后再试")
        bucket.append(now)


def check_tts_rate_limit(device_id: str) -> None:
    _check_rate_limit(device_id, "tts", TTS_RATE_LIMIT)


def check_asr_rate_limit(device_id: str) -> None:
    _check_rate_limit(device_id, "asr", ASR_RATE_LIMIT)


def reset_rate_limits(device_id: str | None = None) -> None:
    """清空限流计数（测试与本地调试用）。"""
    with _lock:
        if device_id is None:
            _hits.clear()
            return
        for key in list(_hits):
            if key[1] == device_id:
                _hits.pop(key, None)


def signed_websocket_url(url: str, api_key: str, api_secret: str) -> str:
    """按讯飞 WebAPI 规则生成带鉴权参数的 wss 地址。

    签名原文：host: {host}\\ndate: {date}\\nGET {path} HTTP/1.1
    """
    parsed = urlparse(url)
    date = formatdate(timeval=None, localtime=False, usegmt=True)
    sign_origin = (
        f"host: {parsed.netloc}\n"
        f"date: {date}\n"
        f"GET {parsed.path} HTTP/1.1"
    )
    digest = hmac.new(
        api_secret.encode("utf-8"), sign_origin.encode("utf-8"), hashlib.sha256
    ).digest()
    signature = base64.b64encode(digest).decode("ascii")
    auth_origin = (
        f'api_key="{api_key}", algorithm="hmac-sha256", '
        f'headers="host date request-line", signature="{signature}"'
    )
    authorization = base64.b64encode(auth_origin.encode("utf-8")).decode("ascii")
    query = urlencode(
        {"authorization": authorization, "date": date, "host": parsed.netloc}
    )
    return f"{url}&{query}" if parsed.query else f"{url}?{query}"


def _connect(url: str, api_key: str, api_secret: str) -> websocket.WebSocket:
    signed = signed_websocket_url(url, api_key, api_secret)
    return websocket.create_connection(
        signed, timeout=20, sslopt={"cert_reqs": ssl.CERT_REQUIRED}
    )


def _tts_once(text: str) -> bytes:
    """单次 TTS：发送一段文本，收齐 mp3 片段后返回二进制。"""
    app_id, api_key, api_secret = _tts_credentials()
    ws = _connect(settings.xf_tts_url, api_key, api_secret)
    try:
        ws.send(
            json.dumps(
                {
                    "common": {"app_id": app_id},
                    "business": {
                        "aue": "lame",
                        "sfl": 1,
                        "auf": "audio/L16;rate=16000",
                        "vcn": settings.xf_tts_vcn,
                        "speed": 50,
                        "volume": 50,
                        "pitch": 50,
                        "tte": "UTF8",
                    },
                    "data": {
                        "status": 2,
                        "text": base64.b64encode(text.encode("utf-8")).decode("ascii"),
                    },
                },
                ensure_ascii=False,
            )
        )
        ws.settimeout(30)
        chunks: list[bytes] = []
        while True:
            raw = ws.recv()
            if not raw:
                break
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            payload = json.loads(raw)
            code = payload.get("code")
            if code not in (0, None):
                raise VoiceError(
                    _sanitize(f"iflytek tts code={code} message={payload.get('message')}")
                )
            data = payload.get("data") or {}
            audio_b64 = data.get("audio")
            if audio_b64:
                chunks.append(base64.b64decode(audio_b64))
            if data.get("status") == 2:
                break
        if not chunks:
            raise VoiceError("iflytek tts returned empty audio")
        return b"".join(chunks)
    finally:
        try:
            ws.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响主流程
            pass


def synthesize(text: str) -> bytes:
    """TTS 入口：校验长度并返回 mp3 二进制。"""
    content = (text or "").strip()
    if not content:
        raise BizError(400, "参数错误", errors=[{"field": "text", "message": "不能为空"}])
    if len(content) > MAX_TTS_CHARS:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "text", "message": f"不能超过 {MAX_TTS_CHARS} 个字符"}],
        )
    if not tts_configured():
        raise BizError(503, "语音合成服务未配置，请联系管理员补充讯飞密钥")
    try:
        return _tts_once(content)
    except BizError:
        raise
    except Exception as exc:
        logger.warning("iflytek tts failed: %s", _sanitize(repr(exc)))
        raise VoiceError(_sanitize(str(exc))) from exc


def transcribe_pcm(pcm: bytes) -> str:
    """ASR 入口：把 16k PCM16 单声道音频送讯飞听写，返回文本。"""
    if not pcm or len(pcm) % 2 != 0:
        raise BizError(400, "参数错误", errors=[{"field": "audio", "message": "音频格式无效"}])
    if len(pcm) < MIN_ASR_BYTES:
        raise BizError(400, "录音太短，请至少说 0.1 秒")
    if len(pcm) > MAX_ASR_BYTES:
        raise BizError(413, "录音太长了，请控制在 20 秒以内")
    if not asr_configured():
        raise BizError(503, "语音识别服务未配置，请联系管理员补充讯飞密钥")

    app_id, api_key, api_secret = _asr_credentials()
    try:
        ws = _connect(settings.xf_asr_url, api_key, api_secret)
        try:
            total = len(pcm)
            offset = 0
            first = True
            while offset < total:
                chunk = pcm[offset : offset + ASR_FRAME_BYTES]
                offset += len(chunk)
                status = 0 if first else (2 if offset >= total else 1)
                frame: dict = {
                    "data": {
                        "status": status,
                        "format": "audio/L16;rate=16000",
                        "encoding": "raw",
                        "audio": base64.b64encode(chunk).decode("ascii"),
                    }
                }
                if first:
                    frame["common"] = {"app_id": app_id}
                    frame["business"] = {
                        "language": "zh_cn",
                        "domain": "iat",
                        "accent": "mandarin",
                        "vad_eos": 3000,
                        "ptt": 1,
                    }
                    first = False
                ws.send(json.dumps(frame, ensure_ascii=False))
                if status != 2:
                    time.sleep(ASR_FRAME_INTERVAL)

            ws.settimeout(30)
            words: list[str] = []
            while True:
                raw = ws.recv()
                if not raw:
                    break
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8", errors="replace")
                payload = json.loads(raw)
                code = payload.get("code")
                if code not in (0, None):
                    raise VoiceError(
                        _sanitize(f"iflytek asr code={code} message={payload.get('message')}")
                    )
                data = payload.get("data") or {}
                result = data.get("result")
                if result:
                    for item in result.get("ws") or []:
                        candidates = item.get("cw") or []
                        if candidates:
                            words.append(str(candidates[0].get("w") or ""))
                if data.get("status") == 2:
                    break
            return "".join(words).strip()
        finally:
            try:
                ws.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响主流程
                pass
    except BizError:
        raise
    except Exception as exc:
        logger.warning("iflytek asr failed: %s", _sanitize(repr(exc)))
        raise VoiceError(_sanitize(str(exc))) from exc
