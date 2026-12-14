"""测试公共夹具：应用实例与「用完即删」的临时景点数据。

设计原则：
- 每组用例自己造数据、自己清理，不依赖也不破坏 data/ 里那 10 条真实景点；
- MySQL 没启动时整组跳过并给出明确原因，避免报一堆连接错误掩盖真正的失败；
- 临时数据统一带 `__TEST__` 前缀，答辩排查时一眼能认出不是业务数据。
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from app import create_app
from app.config import settings
from app.db import execute, fetch_one, insert

TEST_PREFIX = "__TEST__"

# 管理端新增景点的最小合法请求体；用例用 {**payload, "name": ...} 覆盖个别字段
DEFAULT_SPOT_PAYLOAD = {
    "name": "",
    "category": "测试分类",
    "district": "测试区县",
    "lng": 118.6,
    "lat": 24.9,
    "summary": "管理端用例专用",
    "description": "管理端用例专用详情",
    "address": "泉州市测试路",
    "status": 1,
    "is_recommend": 0,
    "sort_order": 100,
}


@pytest.fixture(scope="session")
def app():
    """整个测试会话共用一个 Flask 应用；数据库连不上时跳过依赖数据库的用例。"""
    application = create_app()
    try:
        with application.app_context():
            fetch_one("SELECT 1")
    except Exception:  # noqa: BLE001 - 连不上库时跳过，不打出一堆堆栈
        pytest.skip("MySQL 未启动或不可连接，跳过依赖数据库的接口用例")
    return application


@pytest.fixture()
def client(app):
    """接口测试客户端；自动带上应用上下文。"""
    return app.test_client()


@pytest.fixture()
def sample_spots(app):
    """造三条临时景点：已上架带讲解词、已上架无讲解词、已下架。

    返回 dict：published / empty / hidden 各自的 id 与名字。
    进出各清一次：进场先扫掉上次异常中断留下的 `__TEST__%` 行，退场只删本次插入的 id，
    保证不会因为一个用例失败就把脏数据或真实景点留在库里。
    """
    suffix = uuid4().hex[:8]
    created: dict[str, dict] = {}

    rows = {
        "published": (f"{TEST_PREFIX}上架景点{suffix}", 1, 1),
        "empty": (f"{TEST_PREFIX}无讲解词{suffix}", 1, 0),
        "hidden": (f"{TEST_PREFIX}已下架{suffix}", 0, 1),
    }

    with app.app_context():
        # 先清历史残留：只按 __TEST__ 前缀删，测试数据与 data/ 里的真实景点不会互相污染
        cleanup_prefix_rows()

        for key, (name, status, is_recommend) in rows.items():
            spot_id = insert(
                "INSERT INTO scenic_spot "
                "(name, category, district, lng, lat, address, open_time, ticket, "
                " image, summary, description, status, is_recommend, sort_order) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    name,
                    "测试分类",
                    "测试区县",
                    118.600000,
                    24.900000,
                    f"泉州市测试路 {suffix} 号",
                    "以景区公告为准",
                    "免费开放（以景区公告为准）",
                    "/static/covers/luoyangqiao.svg",
                    f"{TEST_PREFIX}简介 {suffix}",
                    f"{TEST_PREFIX}详情 {suffix}",
                    status,
                    is_recommend,
                    9000,
                ),
            )
            created[key] = {"id": spot_id, "name": name}

        # 只给 published 和 hidden 各挂一条讲解词，empty 用来验证「200 + 空列表」
        for key in ("published", "hidden"):
            execute(
                "INSERT INTO guide_text (spot_id, title, content, source, sort_order) "
                "VALUES (%s,%s,%s,%s,%s)",
                (created[key]["id"], f"{TEST_PREFIX}讲解词 {key}", "测试用讲解内容", "单元测试", 1),
            )

    yield created

    with app.app_context():
        ids = tuple(item["id"] for item in created.values())
        placeholders = ",".join(["%s"] * len(ids))
        execute(f"DELETE FROM guide_text WHERE spot_id IN ({placeholders})", ids)
        execute(f"DELETE FROM scenic_spot WHERE id IN ({placeholders})", ids)


def cleanup_prefix_rows() -> None:
    """删除所有 `__TEST__%` 景点及其讲解词；供夹具进场时兜底清理。"""
    execute(
        "DELETE g FROM guide_text g JOIN scenic_spot s ON s.id = g.spot_id "
        "WHERE s.name LIKE %s",
        (f"{TEST_PREFIX}%",),
    )
    execute("DELETE FROM scenic_spot WHERE name LIKE %s", (f"{TEST_PREFIX}%",))


@pytest.fixture()
def admin_headers(client):
    """用默认管理员登录拿 token；账号不可用时跳过，避免误报成接口失败。"""
    response = client.post(
        "/api/admin/login", json={"username": "admin", "password": "Admin@123456"}
    )
    if response.status_code != 200:
        pytest.skip("默认管理员不可用，跳过管理端接口用例")
    return {"Authorization": f"Bearer {response.get_json()['data']['token']}"}


@pytest.fixture()
def spot_payload():
    """返回一份新的景点请求体副本，避免用例之间互相污染。"""
    return dict(DEFAULT_SPOT_PAYLOAD)


@pytest.fixture()
def workspace(app):
    """管理端用例的数据工厂：建景点、登记上传文件，结束时统一清理。"""
    created_ids: list[int] = []
    uploaded: list[Path] = []

    def make_spot(client, headers, **overrides) -> int:
        payload = {
            **DEFAULT_SPOT_PAYLOAD,
            "name": f"{TEST_PREFIX}管理端{uuid4().hex[:8]}",
            **overrides,
        }
        response = client.post("/api/admin/spots", json=payload, headers=headers)
        assert response.status_code == 200, response.get_json()
        spot_id = response.get_json()["data"]["id"]
        created_ids.append(spot_id)
        return spot_id

    def track_upload(url: str) -> None:
        uploaded.append(settings.upload_dir / url.removeprefix("/uploads/"))

    yield {"make_spot": make_spot, "track_upload": track_upload}

    with app.app_context():
        for spot_id in created_ids:
            # 子表先删：打卡/收藏/问答都可能引用景点，外键 RESTRICT 会挡住删除
            for table in ("checkin", "favorite", "chat_log", "guide_text"):
                execute(f"DELETE FROM {table} WHERE spot_id = %s", (spot_id,))
            execute("DELETE FROM scenic_spot WHERE id = %s", (spot_id,))
    for path in uploaded:
        path.unlink(missing_ok=True)


@pytest.fixture()
def spot_id(client, admin_headers, workspace):
    """借管理端造一个上架景点，供收藏、打卡、导出等任务三用例复用。"""
    return workspace["make_spot"](client, admin_headers)
