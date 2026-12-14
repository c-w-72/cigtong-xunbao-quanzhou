"""任务四管理端回归：AI 问答记录列表、详情、标差评。

先借学生端接口造一条真实记录（mock 上游），再走管理端验证：
脱敏设备号、完整答案、is_bad 过滤与幂等标记。
"""

from __future__ import annotations

import pytest
from app import ai as ai_module
from app.db import execute, fetch_one

DEVICE = "55555555-6666-7777-8888-999999999999"


@pytest.fixture()
def ai_log(app, client, monkeypatch, admin_headers):
    """造一条问答记录，返回它的 log_id；结束时清掉该设备的所有记录。"""
    monkeypatch.setattr(ai_module, "configured", lambda: True)
    monkeypatch.setattr(ai_module, "stream_upstream", lambda messages: iter(["可以问我", "泉州世遗。"]))
    ai_module.reset_rate_limit(DEVICE)

    def cleanup() -> None:
        row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (DEVICE,))
        if row:
            execute("DELETE FROM chat_log WHERE user_id = %s", (row["id"],))
            execute("DELETE FROM `user` WHERE id = %s", (row["id"],))

    with app.app_context():
        cleanup()

    response = client.post(
        "/api/ai/chat", json={"question": "开元寺有什么看点？"}, headers={"X-Device-Id": DEVICE}
    )
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    log_id = int(body.rsplit('"log_id":', 1)[1].split(",")[0].strip())

    yield log_id

    with app.app_context():
        cleanup()
    ai_module.reset_rate_limit(DEVICE)


def test_ai_logs_require_token(client):
    """未登录 401。"""
    assert client.get("/api/admin/ai-logs").status_code == 401


def test_ai_logs_list_and_filters(client, admin_headers, ai_log):
    """列表能看到刚写的记录，设备号脱敏；is_bad 非法 400。"""
    response = client.get("/api/admin/ai-logs?page_size=100", headers=admin_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]
    row = next(item for item in data["list"] if item["id"] == ai_log)
    assert row["device_id"] == "5555****9999"
    assert row["question"] == "开元寺有什么看点？"
    assert row["answer_preview"].startswith("可以问我")

    assert client.get("/api/admin/ai-logs?is_bad=2", headers=admin_headers).status_code == 400


def test_ai_log_detail(client, admin_headers, ai_log):
    """详情包含完整答案与 provider/model；不存在 404。"""
    detail = client.get(f"/api/admin/ai-logs/{ai_log}", headers=admin_headers)
    assert detail.status_code == 200
    data = detail.get_json()["data"]
    assert data["answer"] == "可以问我泉州世遗。"
    assert data["provider"] and data["model"]
    assert client.get("/api/admin/ai-logs/999999999", headers=admin_headers).status_code == 404


def test_ai_log_mark_bad_idempotent(client, admin_headers, ai_log):
    """标差评两次结果一致；可按 is_bad=1 过滤；非法值 400。"""
    first = client.patch(
        f"/api/admin/ai-logs/{ai_log}/bad", json={"is_bad": True}, headers=admin_headers
    )
    second = client.patch(
        f"/api/admin/ai-logs/{ai_log}/bad", json={"is_bad": True}, headers=admin_headers
    )
    assert first.status_code == 200 and second.status_code == 200
    assert second.get_json()["data"]["is_bad"] == 1

    filtered = client.get("/api/admin/ai-logs?is_bad=1&page_size=100", headers=admin_headers)
    assert any(item["id"] == ai_log for item in filtered.get_json()["data"]["list"])

    unmark = client.patch(
        f"/api/admin/ai-logs/{ai_log}/bad", json={"is_bad": False}, headers=admin_headers
    )
    assert unmark.get_json()["data"]["is_bad"] == 0

    assert (
        client.patch(
            f"/api/admin/ai-logs/{ai_log}/bad", json={"is_bad": "maybe"}, headers=admin_headers
        ).status_code
        == 400
    )
