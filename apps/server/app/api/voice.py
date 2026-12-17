"""语音能力接口：TTS 朗读与 ASR 语音听写（讯飞 WebAPI 后端代理）。

分层位置：api 层；上游调用在 voice.py。
依赖方向：api → auth / voice / errors / response / utils。
关键约束：
- 设备头缺失 400、停用 403（都在装饰器里）；
- 密钥只在服务端；未配置 503，上游失败 502，不向前端泄露上游原文；
- 文本 ≤ 2000 字；ASR 音频为 16k/16bit/单声道 PCM，最长 20 秒；
- 每次请求前做进程内限流：TTS 30 次/分钟、ASR 10 次/分钟。
"""

from __future__ import annotations

from flask import Blueprint, Response, request

from .. import voice
from ..auth import current_user, device_required
from ..errors import BizError
from ..response import ok
from ..utils import json_body

voice_bp = Blueprint("voice", __name__)


@voice_bp.post("/tts")
@device_required(write=True)
def tts():
    """POST /api/tts：{text} → audio/mpeg 二进制。"""
    data = json_body()
    text = str(data.get("text") or "").strip()
    if not text:
        raise BizError(400, "参数错误", errors=[{"field": "text", "message": "不能为空"}])
    if len(text) > voice.MAX_TTS_CHARS:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "text", "message": f"不能超过 {voice.MAX_TTS_CHARS} 个字符"}],
        )
    if not voice.tts_configured():
        raise BizError(503, "语音合成服务未配置，请联系管理员补充讯飞密钥")

    user = current_user()
    voice.check_tts_rate_limit(user["device_id"])
    try:
        audio = voice.synthesize(text)
    except voice.VoiceError:
        raise BizError(502, "语音合成暂时不可用，请稍后再试") from None

    return Response(
        audio,
        mimetype="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )


@voice_bp.post("/asr")
@device_required(write=True)
def asr():
    """POST /api/asr：audio/octet-stream（PCM16LE 16k 单声道）→ {text}。"""
    pcm = request.get_data(cache=False)
    if not pcm:
        raise BizError(400, "参数错误", errors=[{"field": "audio", "message": "音频不能为空"}])
    if len(pcm) % 2 != 0:
        raise BizError(400, "参数错误", errors=[{"field": "audio", "message": "音频格式无效"}])
    if len(pcm) < voice.MIN_ASR_BYTES:
        raise BizError(400, "录音太短，请至少说 0.1 秒")
    if len(pcm) > voice.MAX_ASR_BYTES:
        raise BizError(413, "录音太长了，请控制在 20 秒以内")
    if not voice.asr_configured():
        raise BizError(503, "语音识别服务未配置，请联系管理员补充讯飞密钥")

    user = current_user()
    voice.check_asr_rate_limit(user["device_id"])
    try:
        text = voice.transcribe_pcm(pcm)
    except voice.VoiceError:
        raise BizError(502, "语音识别暂时不可用，请稍后再试") from None
    if not text.strip():
        raise BizError(400, "没有识别到语音内容，请靠近麦克风再说一次")
    return ok({"text": text})
