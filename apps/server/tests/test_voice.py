"""语音接口回归：TTS 与 ASR 的鉴权、参数校验、未配置、限流与上游异常（不访问真实讯飞）。"""

from __future__ import annotations

import base64
from urllib.parse import parse_qs, urlparse

import pytest
from app import voice as voice_module
from app.db import execute, fetch_one

DEVICE = "ffffffff-1111-4222-8333-ffffffffffff"


@pytest.fixture()
def voice_device(app):
    """干净的语音测试设备：进场清残留，退场再清一次，并重置限流桶。"""
    voice_module.reset_rate_limits(DEVICE)

    def cleanup() -> None:
        row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (DEVICE,))
        if not row:
            return
        user_id = row["id"]
        execute("DELETE FROM chat_log WHERE user_id = %s", (user_id,))
        execute("DELETE FROM checkin WHERE user_id = %s", (user_id,))
        execute("DELETE FROM favorite WHERE user_id = %s", (user_id,))
        execute("DELETE FROM `user` WHERE id = %s", (user_id,))

    with app.app_context():
        cleanup()
    yield DEVICE
    with app.app_context():
        cleanup()
    voice_module.reset_rate_limits(DEVICE)


def test_voice_requires_device_header(client):
    """缺设备头：TTS 与 ASR 都返回 400。"""
    assert client.post("/api/tts", json={"text": "你好"}).status_code == 400
    response = client.post(
        "/api/asr",
        data=b"\x00" * voice_module.MIN_ASR_BYTES,
        content_type="application/octet-stream",
    )
    assert response.status_code == 400


def test_signed_websocket_url_contains_auth():
    """按讯飞规则拼出的地址：host/date/authorization 齐全，且签名信息可解出 api_key。"""
    url = voice_module.signed_websocket_url(
        "wss://tts-api.xfyun.cn/v2/tts", "test-key", "test-secret"
    )
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert parsed.netloc == "tts-api.xfyun.cn"
    assert query["host"] == ["tts-api.xfyun.cn"]
    assert query["date"]
    origin = base64.b64decode(query["authorization"][0]).decode("utf-8")
    assert origin.startswith('api_key="test-key"')
    assert 'headers="host date request-line"' in origin
    assert "signature=" in origin


def test_tts_validation_unconfigured_and_ok(client, voice_device, monkeypatch):
    """TTS：空文本 400、超长 400、未配置 503、正常返回音频、上游异常 502。"""
    headers = {"X-Device-Id": voice_device}
    monkeypatch.setattr(voice_module, "tts_configured", lambda: False)

    assert client.post("/api/tts", json={"text": "   "}, headers=headers).status_code == 400
    too_long = "说" * (voice_module.MAX_TTS_CHARS + 1)
    assert client.post("/api/tts", json={"text": too_long}, headers=headers).status_code == 400
    assert client.post("/api/tts", json={"text": "你好"}, headers=headers).status_code == 503

    monkeypatch.setattr(voice_module, "tts_configured", lambda: True)
    seen: list[str] = []
    monkeypatch.setattr(
        voice_module,
        "synthesize",
        lambda text: (seen.append(text) or b"ID3fake-mp3"),
    )
    response = client.post("/api/tts", json={"text": "洛阳桥"}, headers=headers)
    assert response.status_code == 200
    assert response.mimetype == "audio/mpeg"
    assert response.get_data() == b"ID3fake-mp3"
    assert seen == ["洛阳桥"]

    def boom(text):
        raise voice_module.VoiceError("upstream boom")

    monkeypatch.setattr(voice_module, "synthesize", boom)
    assert client.post("/api/tts", json={"text": "洛阳桥"}, headers=headers).status_code == 502


def test_asr_validation_unconfigured_and_ok(client, voice_device, monkeypatch):
    """ASR：空/过短/奇数长度 400、超长 413、未配置 503、正常识别、空结果 400、上游 502。"""
    headers = {"X-Device-Id": voice_device}
    monkeypatch.setattr(voice_module, "asr_configured", lambda: False)

    octet = "application/octet-stream"
    assert client.post("/api/asr", data=b"", headers=headers, content_type=octet).status_code == 400
    assert (
        client.post("/api/asr", data=b"\x00" * 100, headers=headers, content_type=octet).status_code
        == 400
    )
    assert (
        client.post(
            "/api/asr", data=b"\x00" * (voice_module.MIN_ASR_BYTES + 1), headers=headers,
            content_type=octet,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/asr", data=b"\x00" * (voice_module.MAX_ASR_BYTES + 2), headers=headers,
            content_type=octet,
        ).status_code
        == 413
    )
    assert (
        client.post(
            "/api/asr", data=b"\x00" * voice_module.MIN_ASR_BYTES, headers=headers,
            content_type=octet,
        ).status_code
        == 503
    )

    monkeypatch.setattr(voice_module, "asr_configured", lambda: True)
    monkeypatch.setattr(voice_module, "transcribe_pcm", lambda pcm: "洛阳桥在哪里？")
    pcm = b"\x01\x00" * (voice_module.MIN_ASR_BYTES // 2)
    response = client.post("/api/asr", data=pcm, headers=headers, content_type=octet)
    assert response.status_code == 200
    assert response.get_json()["data"]["text"] == "洛阳桥在哪里？"

    monkeypatch.setattr(voice_module, "transcribe_pcm", lambda pcm: "")
    assert client.post("/api/asr", data=pcm, headers=headers, content_type=octet).status_code == 400

    def boom(pcm):
        raise voice_module.VoiceError("upstream boom")

    monkeypatch.setattr(voice_module, "transcribe_pcm", boom)
    assert client.post("/api/asr", data=pcm, headers=headers, content_type=octet).status_code == 502


def test_voice_rate_limited(client, voice_device, monkeypatch):
    """ASR 同一设备 1 分钟最多 10 次，第 11 次返回 429。"""
    monkeypatch.setattr(voice_module, "asr_configured", lambda: True)
    monkeypatch.setattr(voice_module, "transcribe_pcm", lambda pcm: "测试语音")
    voice_module.reset_rate_limits(voice_device)
    headers = {"X-Device-Id": voice_device}
    pcm = b"\x01\x00" * (voice_module.MIN_ASR_BYTES // 2)
    for _ in range(voice_module.ASR_RATE_LIMIT):
        assert (
            client.post(
                "/api/asr", data=pcm, headers=headers, content_type="application/octet-stream"
            ).status_code
            == 200
        )
    limited = client.post(
        "/api/asr", data=pcm, headers=headers, content_type="application/octet-stream"
    )
    assert limited.status_code == 429


def test_disabled_user_cannot_use_voice(client, voice_device, monkeypatch, admin_headers):
    """被停用设备：语音接口按写接口处理，返回 403。"""
    headers = {"X-Device-Id": voice_device}
    user_id = client.get("/api/me", headers=headers).get_json()["data"]["id"]
    client.patch(f"/api/admin/users/{user_id}/status", json={"status": 0}, headers=admin_headers)
    monkeypatch.setattr(voice_module, "tts_configured", lambda: True)
    monkeypatch.setattr(voice_module, "synthesize", lambda text: b"ID3")
    assert client.post("/api/tts", json={"text": "你好"}, headers=headers).status_code == 403
    client.patch(f"/api/admin/users/{user_id}/status", json={"status": 1}, headers=admin_headers)
