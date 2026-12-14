"""任务三管理端回归：用户列表/启停、盖章记录列表与 CSV 导出安全。

重点盯两件事：
1. CSV 必须以 UTF-8 BOM 开头（Excel 打开不乱码）；
2. 以 `=` `+` `-` `@` 开头的单元格必须被转义，否则导出文件在 Excel 里会被当公式执行。
"""

from __future__ import annotations

import pytest
from app.db import execute, fetch_one

DEVICE = "22222222-3333-4444-5555-666666666666"


@pytest.fixture()
def csv_user(app):
    """一个专门用来验证导出的设备用户：昵称故意写成公式，用完删干净。"""
    with app.app_context():
        row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (DEVICE,))
        if row:
            execute("DELETE FROM checkin WHERE user_id = %s", (row["id"],))
            execute("DELETE FROM favorite WHERE user_id = %s", (row["id"],))
            execute("DELETE FROM `user` WHERE id = %s", (row["id"],))
    yield DEVICE
    with app.app_context():
        row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (DEVICE,))
        if row:
            execute("DELETE FROM checkin WHERE user_id = %s", (row["id"],))
            execute("DELETE FROM favorite WHERE user_id = %s", (row["id"],))
            execute("DELETE FROM `user` WHERE id = %s", (row["id"],))


def test_admin_users_list_and_validation(client, admin_headers, csv_user):
    """用户列表分页正常、设备号脱敏；status 非法 400；未登录 401。"""
    headers = {"X-Device-Id": csv_user}
    client.get("/api/me", headers=headers)
    client.put("/api/me", json={"nickname": "=1+1"}, headers=headers)

    assert client.get("/api/admin/users").status_code == 401

    response = client.get("/api/admin/users?page_size=100", headers=admin_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["total"] >= 1
    item = next(row for row in data["list"] if row["device_id"] == "2222****6666")
    assert item["nickname"] == "=1+1"

    assert client.get("/api/admin/users?status=9", headers=admin_headers).status_code == 400


def test_admin_user_status_validation(client, admin_headers, csv_user):
    """status 非 0/1 → 400；用户不存在 → 404。"""
    user_id = client.get("/api/me", headers={"X-Device-Id": csv_user}).get_json()["data"]["id"]
    bad = client.patch(
        f"/api/admin/users/{user_id}/status", json={"status": 7}, headers=admin_headers
    )
    assert bad.status_code == 400
    missing = client.patch(
        "/api/admin/users/999999999/status", json={"status": 0}, headers=admin_headers
    )
    assert missing.status_code == 404


def test_admin_checkins_list(client, admin_headers, csv_user, spot_id):
    """打卡记录列表带昵称与脱敏设备号；非法日期与 spot_id 400。"""
    headers = {"X-Device-Id": csv_user, "Content-Type": "application/json"}
    client.put("/api/me", json={"nickname": "=1+1"}, headers=headers)
    spot = client.get(f"/api/spots/{spot_id}").get_json()["data"]
    assert (
        client.post(
            "/api/checkins",
            json={"spot_id": spot_id, "lat": spot["lat"], "lng": spot["lng"]},
            headers=headers,
        ).status_code
        == 200
    )

    listed = client.get("/api/admin/checkins?page_size=100", headers=admin_headers)
    assert listed.status_code == 200
    data = listed.get_json()["data"]
    assert data["total"] >= 1
    row = next(item for item in data["list"] if item["spot_id"] == spot_id)
    assert row["device_id"] == "2222****6666"
    assert row["nickname"] == "=1+1"

    assert client.get("/api/admin/checkins?start=2026-13-40", headers=admin_headers).status_code == 400
    assert client.get("/api/admin/checkins?spot_id=abc", headers=admin_headers).status_code == 400


def test_export_requires_token(client):
    """未登录不能导出。"""
    assert client.get("/api/admin/checkins/export").status_code == 401


def test_export_csv_bom_and_injection_escape(client, admin_headers, csv_user, spot_id):
    """导出文件以 BOM 开头，公式型昵称被前置单引号，中文表头完整。"""
    headers = {"X-Device-Id": csv_user}
    client.put("/api/me", json={"nickname": "=1+1"}, headers=headers)
    spot = client.get(f"/api/spots/{spot_id}").get_json()["data"]
    client.post(
        "/api/checkins",
        json={"spot_id": spot_id, "lat": spot["lat"], "lng": spot["lng"]},
        headers=headers,
    )

    response = client.get(f"/api/admin/checkins/export?spot_id={spot_id}", headers=admin_headers)
    assert response.status_code == 200
    assert response.mimetype.startswith("text/csv")
    raw = response.data
    assert raw.startswith(b"\xef\xbb\xbf"), "缺少 UTF-8 BOM，Excel 打开会乱码"

    text = raw.decode("utf-8-sig")
    lines = [line for line in text.splitlines() if line.strip()]
    assert lines[0].startswith("记录ID,用户ID,昵称")
    assert any("'=1+1" in line for line in lines[1:]), "公式注入没有被转义"
    assert response.headers.get("X-Row-Count")
