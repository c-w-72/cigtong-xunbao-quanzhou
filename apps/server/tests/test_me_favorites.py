"""任务三接口回归：设备身份、收藏幂等、停用边界、我的打卡。

覆盖口径（与 docs/01 第四节一致）：
- 缺/非法 X-Device-Id → 400；首次访问自动建用户且 device_id 脱敏；
- PUT /api/me 只改昵称头像，改 status 无效；
- 收藏重复调用库内仍 1 行，取消未收藏也 200；
- 停用用户：写 403、读 200；
- 打卡：半径内 200 且落 distance/radius，半径外 400 且带结构化距离。

设备号用固定 UUID，用户与收藏/打卡数据在用例结束时清理。
"""

from __future__ import annotations

import pytest
from app.db import execute, fetch_one
from app.geo import haversine_m

DEVICE = "11111111-2222-3333-4444-555555555555"


def _cleanup_device(device_id: str) -> None:
    """按设备号清掉该用户的打卡、收藏与用户行（外键顺序：子表先删）。"""
    row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (device_id,))
    if not row:
        return
    user_id = row["id"]
    execute("DELETE FROM checkin WHERE user_id = %s", (user_id,))
    execute("DELETE FROM favorite WHERE user_id = %s", (user_id,))
    execute("DELETE FROM `user` WHERE id = %s", (user_id,))


@pytest.fixture()
def device(app):
    """一个干净的测试设备：进场先清残留，退场再清一次。"""
    with app.app_context():
        _cleanup_device(DEVICE)
    yield DEVICE
    with app.app_context():
        _cleanup_device(DEVICE)


def test_me_requires_device(client):
    """没有设备头 400，格式不对也 400。"""
    assert client.get("/api/me").status_code == 400
    assert client.get("/api/me", headers={"X-Device-Id": "not-a-uuid"}).status_code == 400


def test_me_creates_user_and_masks_device(client, device):
    """首次访问自动建用户；device_id 脱敏，前 4 后 4 保留。"""
    response = client.get("/api/me", headers={"X-Device-Id": device})
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["device_id"] == "1111****5555"
    assert data["status"] == 1
    assert data["nickname"]


def test_me_update_profile_ignores_status(client, device):
    """改昵称成功；请求体里的 status 不生效。"""
    headers = {"X-Device-Id": device}
    updated = client.put(
        "/api/me", json={"nickname": "研学小队长", "status": 0}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["nickname"] == "研学小队长"
    assert client.get("/api/me", headers=headers).get_json()["data"]["status"] == 1


def test_favorites_idempotent(client, device, spot_id):
    """连续收藏两次库内仍 1 行；取消两次都 200。"""
    headers = {"X-Device-Id": device}
    first = client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers)
    second = client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers)
    assert first.status_code == 200 and second.status_code == 200
    assert second.get_json()["data"]["favorited"] is True

    with client.application.app_context():
        row = fetch_one(
            "SELECT COUNT(*) AS c FROM favorite f JOIN `user` u ON u.id = f.user_id "
            "WHERE u.device_id = %s AND f.spot_id = %s",
            (device, spot_id),
        )
    assert row["c"] == 1

    assert client.get(
        f"/api/favorites/status?spot_id={spot_id}", headers=headers
    ).get_json()["data"]["favorited"] is True

    for _ in range(2):
        removed = client.delete(f"/api/favorites/{spot_id}", headers=headers)
        assert removed.status_code == 200
        assert removed.get_json()["data"]["favorited"] is False


def test_favorites_rejects_missing_spot(client, device):
    """收藏不存在的景点 404；spot_id 非法 400。"""
    headers = {"X-Device-Id": device}
    assert (
        client.post("/api/favorites", json={"spot_id": 999999999}, headers=headers).status_code
        == 404
    )
    assert client.post("/api/favorites", json={"spot_id": "abc"}, headers=headers).status_code == 400


def test_disabled_user_write_403_read_200(client, device, spot_id, admin_headers, app):
    """停用后写 403、读仍 200；重新启用后写恢复。"""
    headers = {"X-Device-Id": device}
    me = client.get("/api/me", headers=headers).get_json()["data"]
    user_id = me["id"]

    off = client.patch(
        f"/api/admin/users/{user_id}/status", json={"status": 0}, headers=admin_headers
    )
    assert off.status_code == 200

    assert client.get("/api/me", headers=headers).status_code == 200
    assert client.get("/api/favorites", headers=headers).status_code == 200
    assert client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers).status_code == 403
    assert (
        client.post(
            "/api/checkins", json={"spot_id": spot_id, "lat": 24.9, "lng": 118.6}, headers=headers
        ).status_code
        == 403
    )

    client.patch(f"/api/admin/users/{user_id}/status", json={"status": 1}, headers=admin_headers)
    assert client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers).status_code == 200


def test_checkin_within_radius_and_mine(client, device, spot_id):
    """半径内打卡 200，distance 与 radius 落库，我的打卡能查到。"""
    headers = {"X-Device-Id": device}
    spot = client.get(f"/api/spots/{spot_id}").get_json()["data"]

    response = client.post(
        "/api/checkins",
        json={"spot_id": spot_id, "lat": spot["lat"], "lng": spot["lng"]},
        headers=headers,
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["distance_m"] == 0
    assert data["radius_m"] == 500

    mine = client.get("/api/checkins/mine", headers=headers).get_json()["data"]
    assert mine["total"] == 1
    assert mine["list"][0]["spot_name"] == spot["name"]
    assert mine["list"][0]["distance_m"] == 0


def test_checkin_outside_radius(client, device, spot_id):
    """偏离 0.05 度（约 5km）时 400，文案含距离与半径，data 带结构化字段。"""
    headers = {"X-Device-Id": device}
    spot = client.get(f"/api/spots/{spot_id}").get_json()["data"]
    lat = spot["lat"] + 0.05
    lng = spot["lng"]

    response = client.post(
        "/api/checkins", json={"spot_id": spot_id, "lat": lat, "lng": lng}, headers=headers
    )
    assert response.status_code == 400
    body = response.get_json()
    expected = haversine_m(lat, lng, spot["lat"], spot["lng"])
    assert body["data"]["distance_m"] == expected
    assert body["data"]["radius_m"] == 500
    assert body["data"]["within_radius"] is False
    assert "超出打卡半径" in body["message"]


def test_checkin_rejects_bad_input(client, device, spot_id):
    """缺坐标、坐标越界、景点不存在分别 400 / 400 / 404。"""
    headers = {"X-Device-Id": device}
    assert client.post("/api/checkins", json={"spot_id": spot_id}, headers=headers).status_code == 400
    assert (
        client.post(
            "/api/checkins", json={"spot_id": spot_id, "lat": 999, "lng": 118.6}, headers=headers
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/checkins", json={"spot_id": 999999999, "lat": 24.9, "lng": 118.6}, headers=headers
        ).status_code
        == 404
    )
