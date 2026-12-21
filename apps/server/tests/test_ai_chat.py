"""任务四 AI 接口回归：欢迎语、SSE 帧、落库、限流与开流前校验。

不依赖真实模型：用 monkeypatch 把 `app.ai.stream_upstream` 换成假生成器，
既能验证帧格式与落库，也能稳定复现「上游故障 → error 帧」。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from app import ai as ai_module
from app.db import execute, fetch_one

DEVICE = "44444444-5555-6666-7777-888888888888"


def _sse_events(body: str) -> list[tuple[str, dict]]:
    """把响应文本解析成 [(event, payload), ...]，顺便验证帧格式。"""
    import json

    events: list[tuple[str, dict]] = []
    for block in body.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        lines = block.splitlines()
        assert lines[0].startswith("event: "), f"帧缺少 event 行：{block!r}"
        assert lines[1].startswith("data: "), f"帧缺少 data 行：{block!r}"
        events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


@pytest.fixture()
def ai_device(app):
    """干净的 AI 测试设备：进场清残留（含问答记录），退场再清一次。"""
    ai_module.reset_rate_limit(DEVICE)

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
    ai_module.reset_rate_limit(DEVICE)


@pytest.fixture()
def fake_stream(monkeypatch):
    """把上游替换成固定片段，并假装三键已配置。"""
    monkeypatch.setattr(ai_module, "configured", lambda: True)
    monkeypatch.setattr(ai_module, "stream_upstream", lambda messages: iter(["洛阳桥", "是宋代的", "跨海石桥。"]))
    return None


def test_welcome_requires_device(client):
    """没有设备头 400。"""
    assert client.get("/api/ai/welcome").status_code == 400


def test_welcome_generic_and_spot(client, ai_device, spot_id):
    """不带 spot_id 给通用欢迎语；带合法 spot_id 带景点名与建议问题。"""
    headers = {"X-Device-Id": ai_device}
    generic = client.get("/api/ai/welcome", headers=headers)
    assert generic.status_code == 200
    data = generic.get_json()["data"]
    assert data["site_name"]
    assert data["spot_id"] is None
    assert len(data["suggested_questions"]) >= 3

    spot = client.get(f"/api/spots/{spot_id}").get_json()["data"]
    scoped = client.get(f"/api/ai/welcome?spot_id={spot_id}", headers=headers).get_json()["data"]
    assert scoped["spot_id"] == spot_id
    assert scoped["spot_name"] == spot["name"]

    assert client.get("/api/ai/welcome?spot_id=999999999", headers=headers).status_code == 404


def test_chat_requires_question(client, ai_device, fake_stream):
    """空问题 400，超长问题 400，非法 conversation_id 400。"""
    headers = {"X-Device-Id": ai_device}
    assert client.post("/api/ai/chat", json={"question": "  "}, headers=headers).status_code == 400
    long_q = "问" * (ai_module.MAX_QUESTION_LEN + 1)
    assert client.post("/api/ai/chat", json={"question": long_q}, headers=headers).status_code == 400
    assert (
        client.post(
            "/api/ai/chat", json={"question": "你好", "conversation_id": "abc"}, headers=headers
        ).status_code
        == 400
    )


def test_chat_streams_meta_delta_done_and_persists(client, ai_device, fake_stream, app):
    """正常流：meta → 3 个 delta → done，且库里留下完整答案。"""
    headers = {"X-Device-Id": ai_device}
    response = client.post("/api/ai/chat", json={"question": "洛阳桥是什么桥？"}, headers=headers)
    assert response.status_code == 200
    assert response.mimetype.startswith("text/event-stream")

    events = _sse_events(response.get_data(as_text=True))
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert names.count("delta") == 3
    assert "".join(payload["content"] for name, payload in events if name == "delta") == (
        "洛阳桥是宋代的跨海石桥。"
    )

    done = events[-1][1]
    assert done["log_id"] > 0
    with app.app_context():
        row = fetch_one(
            "SELECT question, answer, provider, model, error_msg FROM chat_log WHERE id = %s",
            (done["log_id"],),
        )
    assert row["question"] == "洛阳桥是什么桥？"
    assert row["answer"] == "洛阳桥是宋代的跨海石桥。"
    assert row["error_msg"] == ""


def test_chat_upstream_failure_emits_error_frame(client, ai_device, monkeypatch, app):
    """上游抛异常：仍先发 meta，再发 error 帧，库里记脱敏摘要。"""
    monkeypatch.setattr(ai_module, "configured", lambda: True)

    def boom(messages):
        yield "前半句"
        raise RuntimeError("upstream timeout")

    monkeypatch.setattr(ai_module, "stream_upstream", boom)

    headers = {"X-Device-Id": ai_device}
    response = client.post("/api/ai/chat", json={"question": "测试故障"}, headers=headers)
    assert response.status_code == 200
    events = _sse_events(response.get_data(as_text=True))
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert "error" in names and "done" not in names
    assert events[-1][1]["code"] == 503

    with app.app_context():
        row = fetch_one(
            "SELECT answer, error_msg FROM chat_log WHERE question = %s ORDER BY id DESC LIMIT 1",
            ("测试故障",),
        )
    assert row["answer"] == "前半句"
    assert "upstream timeout" in row["error_msg"]


def test_chat_503_when_not_configured(client, ai_device, monkeypatch):
    """三键缺失时开流前就 503，不产生半截流。"""
    ai_module.reset_rate_limit(ai_device)
    monkeypatch.setattr(ai_module, "configured", lambda: False)
    response = client.post(
        "/api/ai/chat", json={"question": "你好"}, headers={"X-Device-Id": ai_device}
    )
    assert response.status_code == 503


def test_chat_rate_limited(client, ai_device, fake_stream):
    """同一设备第 11 次提问返回 429。"""
    ai_module.reset_rate_limit(ai_device)
    headers = {"X-Device-Id": ai_device}
    for index in range(ai_module.RATE_LIMIT):
        assert (
            client.post("/api/ai/chat", json={"question": f"第 {index} 问"}, headers=headers).status_code
            == 200
        )
    limited = client.post("/api/ai/chat", json={"question": "再问一次"}, headers=headers)
    assert limited.status_code == 429


def test_disabled_user_can_read_welcome_but_not_chat(client, ai_device, fake_stream, admin_headers):
    """停用用户：欢迎语（只读）仍 200，提问 403 且不消耗限流额度。"""
    headers = {"X-Device-Id": ai_device}
    user_id = client.get("/api/me", headers=headers).get_json()["data"]["id"]
    client.patch(f"/api/admin/users/{user_id}/status", json={"status": 0}, headers=admin_headers)

    assert client.get("/api/ai/welcome", headers=headers).status_code == 200
    blocked = client.post("/api/ai/chat", json={"question": "还能问吗"}, headers=headers)
    assert blocked.status_code == 403
    assert blocked.get_json()["code"] == 403

    client.patch(f"/api/admin/users/{user_id}/status", json={"status": 1}, headers=admin_headers)


def test_chat_abort_persists_partial_answer(client, ai_device, monkeypatch, app):
    """客户端中途断开（点「停止」）：已生成的半截回答照样落库，error_msg 记 client disconnected。"""
    monkeypatch.setattr(ai_module, "configured", lambda: True)
    ai_module.reset_rate_limit(ai_device)

    def slow_stream(messages):
        yield "前半句"
        yield "后半句"
        yield "第三句"

    monkeypatch.setattr(ai_module, "stream_upstream", slow_stream)
    headers = {"X-Device-Id": ai_device}
    response = client.post(
        "/api/ai/chat",
        json={"question": "测试中止"},
        headers=headers,
        buffered=False,
    )
    assert response.status_code == 200

    # 读到第一个 delta 就断开，模拟浏览器 AbortController.abort()
    iterator = iter(response.response)
    first = next(iterator)
    first_text = first.decode("utf-8") if isinstance(first, bytes) else str(first)
    assert "meta" in first_text
    second = next(iterator)
    second_text = second.decode("utf-8") if isinstance(second, bytes) else str(second)
    assert "前半句" in second_text
    response.close()
    iterator.close()

    with app.app_context():
        row = fetch_one(
            "SELECT answer, error_msg FROM chat_log WHERE question = %s ORDER BY id DESC LIMIT 1",
            ("测试中止",),
        )
    assert row is not None
    assert row["answer"] == "前半句"
    assert row["error_msg"] == "client disconnected"


def test_chat_truncates_overlong_answer(client, ai_device, monkeypatch, app):
    """上游失控输出超长文本时，回答长度被硬上限截断，不会写爆数据库。"""
    monkeypatch.setattr(ai_module, "configured", lambda: True)
    ai_module.reset_rate_limit(ai_device)
    piece = "长" * 1000
    monkeypatch.setattr(
        ai_module,
        "stream_upstream",
        lambda messages: (piece for _ in range(ai_module.MAX_ANSWER_CHARS // 1000 + 5)),
    )
    response = client.post(
        "/api/ai/chat",
        json={"question": "超长回答测试"},
        headers={"X-Device-Id": ai_device},
    )
    assert response.status_code == 200
    events = _sse_events(response.get_data(as_text=True))
    assert "done" in [name for name, _ in events]
    done = [payload for name, payload in events if name == "done"][-1]
    with app.app_context():
        row = fetch_one(
            "SELECT answer FROM chat_log WHERE id = %s",
            (done["log_id"],),
        )
    assert len(row["answer"]) == ai_module.MAX_ANSWER_CHARS


def test_upstream_payload_for_spark_and_generic(monkeypatch):
    """Spark-X2.6-4B 关闭思考并用 max_completion_tokens；通用 OpenAI 兼容保留 max_tokens。"""
    spark = SimpleNamespace(
        ai_model="spark-x2.6-4b",
        ai_api_url="https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions",
    )
    monkeypatch.setattr(ai_module, "settings", spark)
    payload = ai_module.build_upstream_payload([{"role": "user", "content": "你好"}])
    assert payload["model"] == "spark-x2.6-4b"
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["max_completion_tokens"] == ai_module.MAX_OUTPUT_TOKENS
    assert "max_tokens" not in payload

    generic = SimpleNamespace(
        ai_model="gpt-4o-mini",
        ai_api_url="https://api.openai.com/v1/chat/completions",
    )
    monkeypatch.setattr(ai_module, "settings", generic)
    payload = ai_module.build_upstream_payload([{"role": "user", "content": "你好"}])
    assert payload["max_tokens"] == ai_module.MAX_OUTPUT_TOKENS
    assert "thinking" not in payload
