"""任务二讲解词接口回归：列表过滤、增删改与 400/404 边界。

数据全部带 `__TEST__` 前缀：先造一个临时景点挂讲解词，结束时按景点删讲解词再删景点。
"""

from __future__ import annotations

from uuid import uuid4

import pytest


@pytest.fixture()
def guide_spot(client, admin_headers, workspace):
    """造一个临时景点，返回它的 id 与名字。"""
    spot_id = workspace["make_spot"](client, admin_headers)
    name = client.get(f"/api/spots/{spot_id}").get_json()["data"]["name"]
    return {"id": spot_id, "name": name}


def test_guides_requires_token(client):
    """未登录 401。"""
    assert client.get("/api/admin/guides").status_code == 401


def test_guides_crud_flow(client, admin_headers, guide_spot):
    """新增 → 列表带 spot_name → 编辑 → 删除。"""
    created = client.post(
        "/api/admin/guides",
        json={
            "spot_id": guide_spot["id"],
            "title": "__TEST__讲解词甲",
            "content": "测试正文",
            "source": "单元测试",
            "sort_order": 3,
        },
        headers=admin_headers,
    )
    assert created.status_code == 200
    guide_id = created.get_json()["data"]["id"]

    listed = client.get(
        f"/api/admin/guides?spot_id={guide_spot['id']}", headers=admin_headers
    )
    assert listed.status_code == 200
    data = listed.get_json()["data"]
    assert data["total"] == 1
    assert data["list"][0]["spot_name"] == guide_spot["name"]
    assert data["list"][0]["sort_order"] == 3

    updated = client.put(
        f"/api/admin/guides/{guide_id}",
        json={
            "spot_id": guide_spot["id"],
            "title": "__TEST__讲解词乙",
            "content": "改过的正文",
            "sort_order": 4,
        },
        headers=admin_headers,
    )
    assert updated.status_code == 200

    detail = client.get(f"/api/spots/{guide_spot['id']}/guides").get_json()["data"]["list"][0]
    assert detail["title"] == "__TEST__讲解词乙"
    assert detail["sort_order"] == 4

    deleted = client.delete(f"/api/admin/guides/{guide_id}", headers=admin_headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/spots/{guide_spot['id']}/guides").get_json()["data"]["total"] == 0


def test_guides_rejects_missing_fields(client, admin_headers, guide_spot):
    """缺 content 400 且 errors 指向 content。"""
    response = client.post(
        "/api/admin/guides",
        json={"spot_id": guide_spot["id"], "title": "__TEST__缺正文"},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert response.get_json()["errors"][0]["field"] == "content"


def test_guides_rejects_unknown_spot(client, admin_headers):
    """引用不存在的景点 404。"""
    response = client.post(
        "/api/admin/guides",
        json={"spot_id": 999999999, "title": "__TEST__野讲解词", "content": "x"},
        headers=admin_headers,
    )
    assert response.status_code == 404


def test_guides_update_missing_404(client, admin_headers, guide_spot):
    """改不存在的讲解词 404。"""
    response = client.put(
        "/api/admin/guides/999999999",
        json={"spot_id": guide_spot["id"], "title": "__TEST__不存在", "content": "x"},
        headers=admin_headers,
    )
    assert response.status_code == 404


def test_guides_list_filter_by_keyword(client, admin_headers, guide_spot):
    """关键词命中标题；乱码关键词返回空列表而不是报错。"""
    marker = f"__TEST__关键词{uuid4().hex[:6]}"
    client.post(
        "/api/admin/guides",
        json={"spot_id": guide_spot["id"], "title": marker, "content": "x"},
        headers=admin_headers,
    )
    hit = client.get(
        f"/api/admin/guides?keyword={marker}", headers=admin_headers
    ).get_json()["data"]
    assert hit["total"] == 1

    miss = client.get("/api/admin/guides?keyword=绝不可能命中的词", headers=admin_headers)
    assert miss.get_json()["data"]["total"] == 0
