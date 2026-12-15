"""教师工作台接口回归：鉴权、结构、与列表接口的一致性、新增盖章后的联动。

不依赖固定的演示数据：数量一致性与「新增一条记录后计数 +1」都是相对断言。
"""

from __future__ import annotations

from datetime import date

import pytest
from app.db import execute, fetch_one

DEVICE = "eeeeeeee-1111-4222-8333-eeeeeeeeeeee"


@pytest.fixture()
def dashboard_device(app):
    """干净的工作台测试设备：进场清残留，退场再清一次。"""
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


def test_dashboard_requires_token(client):
    """未登录 401。"""
    assert client.get("/api/admin/dashboard/summary").status_code == 401


def test_dashboard_shape_and_consistency(client, admin_headers):
    """结构完整，计数与管理端/学生端列表接口一致。"""
    response = client.get("/api/admin/dashboard/summary", headers=admin_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]

    for key in ("counts", "trend", "top_spots", "recent_checkins", "recent_ai_logs"):
        assert key in data, key

    counts = data["counts"]
    expected = {
        "spots": client.get("/api/admin/spots?page_size=1", headers=admin_headers).get_json()["data"]["total"],
        "spots_published": client.get("/api/spots?page_size=1").get_json()["data"]["total"],
        "students": client.get("/api/admin/users?page_size=1", headers=admin_headers).get_json()["data"]["total"],
        "guides": client.get("/api/admin/guides?page_size=1", headers=admin_headers).get_json()["data"]["total"],
        "checkins": client.get("/api/admin/checkins?page_size=1", headers=admin_headers).get_json()["data"]["total"],
        "ai_logs": client.get("/api/admin/ai-logs?page_size=1", headers=admin_headers).get_json()["data"]["total"],
    }
    for key, value in expected.items():
        assert counts[key] == value, key

    trend = data["trend"]
    assert len(trend) == 7
    dates = [item["date"] for item in trend]
    assert dates == sorted(dates)
    assert dates[-1] == date.today().isoformat()

    assert len(data["top_spots"]) <= 5
    assert [item["count"] for item in data["top_spots"]] == sorted(
        [item["count"] for item in data["top_spots"]], reverse=True
    )
    assert len(data["recent_checkins"]) <= 5
    assert len(data["recent_ai_logs"]) <= 5


def test_dashboard_reflects_new_checkin(client, admin_headers, workspace, dashboard_device):
    """新增一条盖章后：总计数 +1、今日趋势 +1、最近记录里出现它。"""
    before = client.get("/api/admin/dashboard/summary", headers=admin_headers).get_json()["data"]

    spot_id = workspace["make_spot"](client, admin_headers)
    spot = client.get(f"/api/spots/{spot_id}").get_json()["data"]
    headers = {"X-Device-Id": dashboard_device}
    created = client.post(
        "/api/checkins",
        json={"spot_id": spot_id, "lat": spot["lat"], "lng": spot["lng"]},
        headers=headers,
    )
    assert created.status_code == 200

    after = client.get("/api/admin/dashboard/summary", headers=admin_headers).get_json()["data"]
    assert after["counts"]["checkins"] == before["counts"]["checkins"] + 1
    assert after["trend"][-1]["count"] == before["trend"][-1]["count"] + 1
    assert after["recent_checkins"][0]["spot_id"] == spot_id
    assert after["counts"]["students"] >= before["counts"]["students"]
