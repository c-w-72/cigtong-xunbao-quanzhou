"""任务二公开接口回归：/api/spots、/api/spots/{id}、/api/spots/{id}/guides。

覆盖口径（与 docs/01 第四节一致）：
- 列表只出上架景点，分页结构完整，坏参数一律 400；
- 详情带 guides 与 is_favorite，不存在/下架统一 404，脏 id 给 400；
- 讲解词分页、无讲解词给 200 空列表，景点不存在给 404。

数据由 conftest.sample_spots 现场造、用完删，不碰 data/ 里的真实景点。
"""

from __future__ import annotations

PAGE_KEYS = {"list", "page", "page_size", "total"}


def test_list_returns_published_only(client, sample_spots):
    """默认分页：只出现上架景点，下架景点不进列表。"""
    response = client.get("/api/spots", query_string={"page_size": 100})
    assert response.status_code == 200
    body = response.get_json()
    assert body["code"] == 0
    assert PAGE_KEYS <= set(body["data"])

    names = {item["name"] for item in body["data"]["list"]}
    assert sample_spots["published"]["name"] in names
    assert sample_spots["empty"]["name"] in names
    assert sample_spots["hidden"]["name"] not in names


def test_list_item_shape(client, sample_spots):
    """列表项字段齐全，且 lng/lat 是数字（前端地图可直接用）。"""
    response = client.get("/api/spots", query_string={"keyword": sample_spots["published"]["name"]})
    body = response.get_json()
    assert body["data"]["total"] == 1
    item = body["data"]["list"][0]
    for field in ("id", "name", "category", "district", "lng", "lat", "summary", "sort_order"):
        assert field in item
    assert isinstance(item["lng"], float)
    assert isinstance(item["lat"], float)


def test_list_keyword_and_filters(client, sample_spots):
    """关键词命中测试数据；区县与分类精确过滤生效。"""
    keyword = sample_spots["published"]["name"]
    hit = client.get("/api/spots", query_string={"keyword": keyword}).get_json()
    assert hit["data"]["total"] == 1

    district = client.get("/api/spots", query_string={"district": "测试区县", "page_size": 100})
    assert district.get_json()["data"]["total"] >= 2

    miss = client.get("/api/spots", query_string={"district": "不存在的区", "page_size": 100})
    assert miss.get_json()["data"]["total"] == 0


def test_list_rejects_bad_pagination(client):
    """页号/页大小越界或非整数都是 400，且 errors 指出字段名。"""
    for query in ({"page": 0}, {"page": "abc"}, {"page_size": 0}, {"page_size": 101}):
        response = client.get("/api/spots", query_string=query)
        assert response.status_code == 400, query
        body = response.get_json()
        assert body["code"] == 400
        assert body["errors"][0]["field"] in query


def test_list_rejects_bad_recommend(client):
    """recommend 只认 0/1，其它值 400。"""
    response = client.get("/api/spots", query_string={"recommend": "2"})
    assert response.status_code == 400
    assert response.get_json()["errors"][0]["field"] == "recommend"


def test_detail_with_guides(client, sample_spots):
    """详情返回 guides 数组与 is_favorite；未带设备头时收藏固定 false。"""
    spot_id = sample_spots["published"]["id"]
    response = client.get(f"/api/spots/{spot_id}")
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["id"] == spot_id
    assert data["is_favorite"] is False
    assert len(data["guides"]) == 1
    assert data["guides"][0]["spot_id"] == spot_id


def test_detail_404_for_hidden_and_missing(client, sample_spots):
    """下架景点与不存在的 id 表现一致：404。"""
    for spot_id in (sample_spots["hidden"]["id"], 999999999):
        response = client.get(f"/api/spots/{spot_id}")
        assert response.status_code == 404, spot_id
        assert response.get_json()["code"] == 404


def test_detail_400_for_bad_id(client):
    """路径不是正整数时给 400，避免脏路径被当成资源不存在。"""
    for path in ("/api/spots/abc", "/api/spots/0", "/api/spots/-1"):
        response = client.get(path)
        assert response.status_code == 400, path


def test_guides_pagination_and_empty(client, sample_spots):
    """讲解词分页：有内容返回列表，无内容返回 200 空列表而不是 404。"""
    published = client.get(f"/api/spots/{sample_spots['published']['id']}/guides")
    assert published.status_code == 200
    data = published.get_json()["data"]
    assert PAGE_KEYS <= set(data)
    assert data["total"] == 1
    assert data["list"][0]["title"].startswith("__TEST__")

    empty = client.get(f"/api/spots/{sample_spots['empty']['id']}/guides")
    assert empty.status_code == 200
    assert empty.get_json()["data"]["total"] == 0
    assert empty.get_json()["data"]["list"] == []


def test_guides_404_for_hidden(client, sample_spots):
    """景点下架时讲解词接口也 404。"""
    response = client.get(f"/api/spots/{sample_spots['hidden']['id']}/guides")
    assert response.status_code == 404


def test_guides_rejects_bad_page_size(client, sample_spots):
    """讲解词分页同样校验 page_size 上限。"""
    spot_id = sample_spots["published"]["id"]
    response = client.get(f"/api/spots/{spot_id}/guides", query_string={"page_size": 500})
    assert response.status_code == 400
