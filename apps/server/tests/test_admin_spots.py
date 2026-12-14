"""任务二管理端接口回归：景点增删改查、上下架、排序与图片上传四道关。

覆盖口径（与 docs/01 第四节一致）：
- 未登录 401；分页参数与 status 非法 400；
- 新增缺字段 400、重名 409、坐标越界 400；
- 编辑不存在 404、改名撞库 409；
- 删除有关联 409 且回计数，清空关联后可删；
- 上传：空 400、超限 413、扩展名不符 415、伪造文件头 415、正常 png 200。

测试数据由 conftest 的 `workspace` 夹具创建并清理，统一带 `__TEST__` 前缀。
"""

from __future__ import annotations

import base64
import io
from uuid import uuid4

# 1x1 透明 PNG，用于验证“真图片能过、假图片被拦”
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_admin_requires_token(client, spot_payload):
    """没有 token 一律 401。"""
    assert client.get("/api/admin/spots").status_code == 401
    assert client.post("/api/admin/spots", json=spot_payload).status_code == 401


def test_admin_list_validation(client, admin_headers):
    """status 非 0/1、分页越界都是 400。"""
    assert client.get("/api/admin/spots?status=2", headers=admin_headers).status_code == 400
    assert client.get("/api/admin/spots?page=0", headers=admin_headers).status_code == 400
    assert client.get("/api/admin/spots?page_size=101", headers=admin_headers).status_code == 400


def test_create_and_list_admin(client, admin_headers, workspace):
    """新增后可查；列表带 status 字段，且能看到自己刚建的下架景点。"""
    hidden_id = workspace["make_spot"](client, admin_headers, status=0)
    response = client.get("/api/admin/spots?status=0&page_size=100", headers=admin_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]
    item = next(row for row in data["list"] if row["id"] == hidden_id)
    assert item["status"] == 0
    assert isinstance(item["lng"], float)


def test_create_rejects_bad_payload(client, admin_headers, spot_payload):
    """缺字段 400、坐标越界 400、status 非 0/1 400。"""
    missing = {key: value for key, value in spot_payload.items() if key != "name"}
    response = client.post("/api/admin/spots", json=missing, headers=admin_headers)
    assert response.status_code == 400
    assert response.get_json()["errors"][0]["field"] == "name"

    bad_lng = {**spot_payload, "name": f"__TEST__越界{uuid4().hex[:8]}", "lng": 200}
    assert client.post("/api/admin/spots", json=bad_lng, headers=admin_headers).status_code == 400

    bad_status = {**spot_payload, "name": f"__TEST__状态{uuid4().hex[:8]}", "status": 5}
    assert client.post("/api/admin/spots", json=bad_status, headers=admin_headers).status_code == 400


def test_create_duplicate_name_409(client, admin_headers, workspace, spot_payload):
    """同名再建一次返回 409。"""
    spot_id = workspace["make_spot"](client, admin_headers)
    name = client.get(f"/api/spots/{spot_id}").get_json()["data"]["name"]
    response = client.post(
        "/api/admin/spots", json={**spot_payload, "name": name}, headers=admin_headers
    )
    assert response.status_code == 409


def test_update_and_conflict(client, admin_headers, workspace, spot_payload):
    """改名成功；改成别人的名字 409；改不存在的 id 404。"""
    first = workspace["make_spot"](client, admin_headers)
    second = workspace["make_spot"](client, admin_headers)
    second_name = client.get(f"/api/spots/{second}").get_json()["data"]["name"]

    updated = client.put(
        f"/api/admin/spots/{first}",
        json={**spot_payload, "name": f"__TEST__改名{uuid4().hex[:6]}", "sort_order": 7},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert client.get(f"/api/spots/{first}").get_json()["data"]["sort_order"] == 7

    conflict = client.put(
        f"/api/admin/spots/{first}",
        json={**spot_payload, "name": second_name},
        headers=admin_headers,
    )
    assert conflict.status_code == 409

    missing = client.put("/api/admin/spots/999999999", json=spot_payload, headers=admin_headers)
    assert missing.status_code == 404


def test_status_toggle_hides_from_public(client, admin_headers, workspace):
    """下架后公开详情 404；再上架恢复。"""
    spot_id = workspace["make_spot"](client, admin_headers)
    assert client.get(f"/api/spots/{spot_id}").status_code == 200

    off = client.patch(
        f"/api/admin/spots/{spot_id}/status", json={"status": 0}, headers=admin_headers
    )
    assert off.status_code == 200
    assert off.get_json()["data"]["status"] == 0
    assert client.get(f"/api/spots/{spot_id}").status_code == 404

    on = client.patch(
        f"/api/admin/spots/{spot_id}/status", json={"status": 1}, headers=admin_headers
    )
    assert on.status_code == 200
    assert client.get(f"/api/spots/{spot_id}").status_code == 200


def test_sort_patch(client, admin_headers, workspace):
    """排序值可改（允许负数），非法值 400。"""
    spot_id = workspace["make_spot"](client, admin_headers)
    ok_response = client.patch(
        f"/api/admin/spots/{spot_id}/sort", json={"sort_order": -5}, headers=admin_headers
    )
    assert ok_response.status_code == 200
    assert ok_response.get_json()["data"]["sort_order"] == -5

    bad = client.patch(
        f"/api/admin/spots/{spot_id}/sort", json={"sort_order": "abc"}, headers=admin_headers
    )
    assert bad.status_code == 400


def test_delete_blocked_by_guides_then_allowed(client, admin_headers, workspace, app):
    """有讲解词时删除 409 并回计数；清掉讲解词后可删。"""
    from app.db import execute

    spot_id = workspace["make_spot"](client, admin_headers)
    with app.app_context():
        execute(
            "INSERT INTO guide_text (spot_id, title, content, source, sort_order) "
            "VALUES (%s,%s,%s,%s,%s)",
            (spot_id, "__TEST__讲解词", "内容", "单元测试", 1),
        )

    blocked = client.delete(f"/api/admin/spots/{spot_id}", headers=admin_headers)
    assert blocked.status_code == 409
    assert blocked.get_json()["data"]["guides"] == 1

    with app.app_context():
        execute("DELETE FROM guide_text WHERE spot_id = %s", (spot_id,))

    deleted = client.delete(f"/api/admin/spots/{spot_id}", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.get_json()["data"]["deleted"] is True
    assert client.get(f"/api/spots/{spot_id}").status_code == 404


def test_upload_requires_token(client):
    """未登录不能上传。"""
    data = {"file": (io.BytesIO(PNG_BYTES), "a.png")}
    assert (
        client.post("/api/admin/upload", data=data, content_type="multipart/form-data").status_code
        == 401
    )


def test_upload_png_ok(client, admin_headers, workspace):
    """正常 png：返回 /uploads/ 路径，落盘文件存在。"""
    response = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(PNG_BYTES), "cover.png")},
        content_type="multipart/form-data",
        headers=admin_headers,
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["url"].startswith("/uploads/")
    assert data["size"] == len(PNG_BYTES)
    workspace["track_upload"](data["url"])


def test_upload_rejects_empty(client, admin_headers):
    """空文件 400。"""
    response = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(b""), "empty.png")},
        content_type="multipart/form-data",
        headers=admin_headers,
    )
    assert response.status_code == 400


def test_upload_rejects_bad_ext_and_fake_type(client, admin_headers):
    """扩展名不在白名单 415；把文本改名成 .jpg 也是 415。"""
    txt = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(b"hello"), "note.txt")},
        content_type="multipart/form-data",
        headers=admin_headers,
    )
    assert txt.status_code == 415

    fake = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(b"not a real image"), "fake.jpg")},
        content_type="multipart/form-data",
        headers=admin_headers,
    )
    assert fake.status_code == 415


def test_upload_rejects_oversize(client, admin_headers):
    """超过 UPLOAD_MAX_MB 的图片 413（文件头合法，确保不是被 415 拦下）。"""
    from app.config import settings

    big = PNG_BYTES + b"\x00" * (settings.upload_max_mb * 1024 * 1024)
    response = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(big), "big.png")},
        content_type="multipart/form-data",
        headers=admin_headers,
    )
    assert response.status_code == 413
