"""研学小组任务（0002_study_tasks）接口回归。

覆盖：管理端权限/校验/创建/详情/筛选/状态/删除；学生邀请码加入与幂等；
真实 checkin 派生学情（completed_spots、progress_percent、active_members、my_done）；
关闭/过期任务拒绝加入；数据只对任务成员与管理员可见。
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from app.api import tasks as tasks_api
from app.db import execute, fetch_one
from app.repositories import spots as spot_repo
from pymysql.err import IntegrityError

DEVICE_A = "55555555-5555-4555-8555-555555555551"
DEVICE_B = "55555555-5555-4555-8555-555555555552"
DEVICE_C = "55555555-5555-4555-8555-555555555553"


def _h(device: str) -> dict:
    return {"X-Device-Id": device}


def _cleanup_users() -> None:
    for device in (DEVICE_A, DEVICE_B, DEVICE_C):
        row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (device,))
        if not row:
            continue
        user_id = row["id"]
        execute("DELETE FROM study_task_member WHERE user_id = %s", (user_id,))
        execute("DELETE FROM chat_log WHERE user_id = %s", (user_id,))
        execute("DELETE FROM checkin WHERE user_id = %s", (user_id,))
        execute("DELETE FROM favorite WHERE user_id = %s", (user_id,))
        execute("DELETE FROM `user` WHERE id = %s", (user_id,))


@pytest.fixture()
def task_workspace(app, client, admin_headers, sample_spots):
    """建任务工厂 + 清理：任务删除（成员级联）、测试用户与其盖章/记录全部清掉。"""
    created: list[int] = []
    with app.app_context():
        _cleanup_users()
        execute("DELETE FROM study_task WHERE title LIKE %s", ("__TEST__任务%",))
        execute("DELETE FROM task_template WHERE name LIKE %s", ("__TEST__模板%",))

    def make_task(**overrides) -> dict:
        payload = {
            "title": f"__TEST__任务{uuid4().hex[:8]}",
            "group_name": "第 1 组",
            "spot_ids": [sample_spots["published"]["id"], sample_spots["empty"]["id"]],
            "deadline": "2099-12-31 23:59:59",
        }
        payload.update(overrides)
        response = client.post("/api/admin/tasks", json=payload, headers=admin_headers)
        assert response.status_code == 200, response.get_json()
        task = response.get_json()["data"]
        created.append(task["id"])
        return task

    yield {"create": make_task, "sample_spots": sample_spots, "admin_headers": admin_headers}

    with app.app_context():
        for task_id in created:
            execute("DELETE FROM study_task WHERE id = %s", (task_id,))
        execute("DELETE FROM study_task WHERE title LIKE %s", ("__TEST__任务%",))
        execute("DELETE FROM task_template WHERE name LIKE %s", ("__TEST__模板%",))
        _cleanup_users()


def test_admin_task_create_validation_and_permission(client, task_workspace, admin_headers):
    """管理端：无 token 401；缺字段/坏时间/空数组/不存在或重复点位 400。"""
    assert client.get("/api/admin/tasks").status_code == 401
    payload = {
        "title": "",
        "group_name": "",
        "spot_ids": [],
        "deadline": "not-a-date",
    }
    bad = client.post("/api/admin/tasks", json=payload, headers=admin_headers)
    assert bad.status_code == 400
    fields = {item["field"] for item in bad.get_json()["errors"]}
    assert {"title", "group_name", "spot_ids", "deadline"} <= fields

    pub = task_workspace["sample_spots"]["published"]["id"]
    empty = task_workspace["sample_spots"]["empty"]["id"]
    assert (
        client.post(
            "/api/admin/tasks",
            json={"title": "x", "group_name": "g", "spot_ids": [999999999]},
            headers=admin_headers,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/admin/tasks",
            json={"title": "x", "group_name": "g", "spot_ids": [pub, pub]},
            headers=admin_headers,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/admin/tasks",
            json={"title": "x", "group_name": "g", "spot_ids": ["abc"]},
            headers=admin_headers,
        ).status_code
        == 400
    )
    # 未登录不能看到任务
    assert client.get("/api/admin/tasks", headers={**admin_headers, "Authorization": ""}).status_code == 401
    # 合法创建：6 位邀请码、初始进度 0
    task = task_workspace["create"]()
    assert len(task["join_code"]) == 6
    assert task["status"] == 1 and task["overdue"] is False
    assert task["total_spots"] == 2 and task["completed_spots"] == 0
    assert task["members_count"] == 0 and task["progress_percent"] == 0
    assert len(task["spots"]) == 2 and task["spots"][0]["id"] in (pub, empty)


def test_admin_task_detail_list_status_delete(client, admin_headers, task_workspace):
    """管理端详情/列表筛选/结束恢复/删除/404；关键词与状态筛选正确。"""
    task = task_workspace["create"]()
    detail = client.get(f"/api/admin/tasks/{task['id']}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.get_json()["data"]["join_code"] == task["join_code"]
    assert client.get("/api/admin/tasks/999999999", headers=admin_headers).status_code == 404

    listed = client.get(
        f"/api/admin/tasks?keyword={task['join_code']}&page=1&page_size=10", headers=admin_headers
    ).get_json()["data"]
    assert listed["total"] >= 1 and listed["list"][0]["id"] == task["id"]
    closed = client.patch(
        f"/api/admin/tasks/{task['id']}/status", json={"status": 0}, headers=admin_headers
    )
    assert closed.status_code == 200 and closed.get_json()["data"]["status"] == 0
    assert (
        client.patch(
            f"/api/admin/tasks/{task['id']}/status", json={"status": 2}, headers=admin_headers
        ).status_code
        == 400
    )
    only_closed = client.get("/api/admin/tasks?status=0&page_size=100", headers=admin_headers).get_json()[
        "data"
    ]["list"]
    assert any(item["id"] == task["id"] for item in only_closed)
    assert client.patch("/api/admin/tasks/999999999/status", json={"status": 0}, headers=admin_headers).status_code == 404

    reopened = client.patch(
        f"/api/admin/tasks/{task['id']}/status", json={"status": 1}, headers=admin_headers
    )
    assert reopened.get_json()["data"]["status"] == 1
    removed = client.delete(f"/api/admin/tasks/{task['id']}", headers=admin_headers)
    assert removed.status_code == 200
    assert client.get(f"/api/admin/tasks/{task['id']}", headers=admin_headers).status_code == 404
    assert client.delete(f"/api/admin/tasks/{task['id']}", headers=admin_headers).status_code == 404


def test_student_join_checkin_progress(client, task_workspace, app):
    """学生邀请码加入（幂等）→ 盖章 → 管理端/我的任务学情实时更新；其他设备隔离。"""
    task = task_workspace["create"]()
    code = task["join_code"]
    pub = task_workspace["sample_spots"]["published"]
    empty = task_workspace["sample_spots"]["empty"]

    assert client.get("/api/tasks/mine").status_code == 400
    assert client.post("/api/tasks/join", json={"code": code}).status_code == 400
    assert client.post("/api/tasks/join", json={"code": "SHORT"}, headers=_h(DEVICE_A)).status_code == 400
    assert (
        client.post("/api/tasks/join", json={"code": "ZZZZZZ"}, headers=_h(DEVICE_A)).status_code == 404
    )

    joined = client.post("/api/tasks/join", json={"code": code.lower()}, headers=_h(DEVICE_A))
    assert joined.status_code == 200
    data = joined.get_json()["data"]
    assert data["id"] == task["id"] and data["my_done_count"] == 0
    again = client.post("/api/tasks/join", json={"code": code}, headers=_h(DEVICE_A))
    assert again.status_code == 200 and again.get_json()["data"]["members_count"] == 1

    # 设备 A 在 published 点位盖章（样例会返回 200）
    checkin = client.post(
        "/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_A)
    )
    assert checkin.status_code == 200, checkin.get_json()
    mine = client.get("/api/tasks/mine", headers=_h(DEVICE_A)).get_json()["data"]
    item = mine["list"][0]
    assert item["id"] == task["id"] and item["completed_spots"] == 1
    assert item["progress_percent"] == 50 and item["active_members"] == 1
    assert item["my_done_count"] == 1 and item["my_done_spot_ids"] == [pub["id"]]
    done_spot = next(spot for spot in item["spots"] if spot["id"] == pub["id"])
    assert done_spot["done"] is True and done_spot["my_done"] is True and done_spot["done_by"]
    assert next(spot for spot in item["spots"] if spot["id"] == empty["id"])["done"] is False

    # 管理端学情看板：1 名成员、1 个点位已打卡、50%
    detail = client.get(
        f"/api/admin/tasks/{task['id']}", headers=task_workspace["admin_headers"]
    ).get_json()["data"]
    assert detail["members_count"] == 1 and detail["completed_spots"] == 1
    assert detail["progress_percent"] == 50 and detail["active_members"] == 1
    assert detail["members"][0]["completed_spots"] == 1
    assert detail["members"][0]["device_id"].count("*") > 0  # 设备号脱敏
    assert detail["recent_checkin_time"] is not None

    # 设备 B 加入并完成第二个点位：小组进度 100%，两个成员均 active
    assert client.post("/api/tasks/join", json={"code": code}, headers=_h(DEVICE_B)).status_code == 200
    checkin2 = client.post(
        "/api/checkins", json={"spot_id": empty["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_B)
    )
    assert checkin2.status_code == 200, checkin2.get_json()
    detail2 = client.get(
        f"/api/admin/tasks/{task['id']}", headers=task_workspace["admin_headers"]
    ).get_json()["data"]
    assert detail2["members_count"] == 2 and detail2["active_members"] == 2
    assert detail2["completed_spots"] == 2 and detail2["progress_percent"] == 100
    assert {member["completed_spots"] for member in detail2["members"]} == {1}
    mine_b = client.get("/api/tasks/mine", headers=_h(DEVICE_B)).get_json()["data"]
    assert mine_b["list"][0]["my_done_spot_ids"] == [empty["id"]]
    mine_a = client.get("/api/tasks/mine", headers=_h(DEVICE_A)).get_json()["data"]
    assert mine_a["list"][0]["completed_spots"] == 2  # 小组进度是汇总的
    assert mine_a["list"][0]["my_done_count"] == 1  # 自己的仍为 1

    # 设备 C 未加入：看不到别人的任务
    assert client.get("/api/tasks/mine", headers=_h(DEVICE_C)).get_json()["data"]["list"] == []
    with app.app_context():
        member = fetch_one(
            "SELECT COUNT(*) AS c FROM study_task_member WHERE task_id = %s", (task["id"],)
        )
        assert member["c"] == 2


def test_closed_and_overdue_tasks_block_join(client, task_workspace, admin_headers):
    """已结束/已过截止时间的任务不能加入，但管理员仍可看到 overdue 标记。"""
    task = task_workspace["create"]()
    assert (
        client.patch(
            f"/api/admin/tasks/{task['id']}/status", json={"status": 0}, headers=admin_headers
        ).status_code
        == 200
    )
    closed = client.post("/api/tasks/join", json={"code": task["join_code"]}, headers=_h(DEVICE_A))
    assert closed.status_code == 400 and "结束" in closed.get_json()["message"]

    overdue_task = task_workspace["create"](deadline="2000-01-01 00:00:00")
    assert overdue_task["overdue"] is True
    overdue = client.post(
        "/api/tasks/join", json={"code": overdue_task["join_code"]}, headers=_h(DEVICE_A)
    )
    assert overdue.status_code == 400 and "截止" in overdue.get_json()["message"]
    # 不设截止时间也可以创建（deadline 为空 → null / 不 overdue）
    open_task = task_workspace["create"](deadline="")
    assert open_task["deadline"] is None and open_task["overdue"] is False
    assert (
        client.post("/api/tasks/join", json={"code": open_task["join_code"]}, headers=_h(DEVICE_A)).status_code
        == 200
    )


def test_join_code_collision_retries_and_batch_spot_lookup(task_workspace, monkeypatch, app):
    """邀请码唯一键撞码时自动换码重试；点位批量查询去重并忽略不存在的 id。"""
    real_create = tasks_api.task_repo.create
    calls = {"count": 0}

    def flaky_create(**kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise IntegrityError(1062, "Duplicate entry 'AAAAAA' for key 'study_task.uk_join_code'")
        return real_create(**kwargs)

    monkeypatch.setattr(tasks_api.task_repo, "create", flaky_create)
    task = task_workspace["create"]()
    assert calls["count"] == 2
    assert len(task["join_code"]) == 6
    assert task["id"] > 0

    with app.app_context():
        pub = task_workspace["sample_spots"]["published"]["id"]
        empty = task_workspace["sample_spots"]["empty"]["id"]
        got = spot_repo.get_many([pub, empty, pub, 999999999])
        assert set(got) == {pub, empty}
        assert got[pub]["id"] == pub and got[empty]["id"] == empty


def test_task_edit_reminder_and_analytics(client, task_workspace, admin_headers):
    """v1.6：任务编辑/延期保留邀请码与成员；成员未打卡清单；排行榜与站点完成率聚合。"""
    task = task_workspace["create"]()
    pub = task_workspace["sample_spots"]["published"]
    empty = task_workspace["sample_spots"]["empty"]
    assert (
        client.post("/api/tasks/join", json={"code": task["join_code"]}, headers=_h(DEVICE_A)).status_code
        == 200
    )
    assert (
        client.post(
            "/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_A)
        ).status_code
        == 200
    )
    detail = client.get(f"/api/admin/tasks/{task['id']}", headers=admin_headers).get_json()["data"]
    member = detail["members"][0]
    assert member["done_spot_ids"] == [pub["id"]]
    assert member["undone_spot_ids"] == [empty["id"]]
    assert member["last_checkin_time"]

    # 编辑/延期：标题/小组/路线/截止时间可改，邀请码、状态、成员关系不变
    updated = client.put(
        f"/api/admin/tasks/{task['id']}",
        json={
            "title": "__TEST__任务-已延期",
            "group_name": "延期后的第 2 组",
            "spot_ids": [pub["id"], empty["id"]],
            "deadline": "2099-12-31 23:59:59",
        },
        headers=admin_headers,
    )
    assert updated.status_code == 200
    data = updated.get_json()["data"]
    assert data["title"] == "__TEST__任务-已延期"
    assert data["group_name"] == "延期后的第 2 组"
    assert data["join_code"] == task["join_code"]
    assert data["members_count"] == 1 and data["completed_spots"] == 1
    assert data["deadline"].startswith("2099-12-31")
    assert (
        client.post("/api/tasks/join", json={"code": task["join_code"]}, headers=_h(DEVICE_B)).status_code
        == 200
    )
    bad_update = client.put(
        f"/api/admin/tasks/{task['id']}",
        json={"title": "", "group_name": "g", "spot_ids": [pub["id"]], "deadline": "bad"},
        headers=admin_headers,
    )
    assert bad_update.status_code == 400
    assert client.put("/api/admin/tasks/999999999", json={"title": "x"}, headers=admin_headers).status_code == 404

    analytics = client.get("/api/admin/tasks/analytics", headers=admin_headers).get_json()["data"]
    assert analytics["overview"]["total_tasks"] >= 1
    row = next(item for item in analytics["leaderboard"] if item["id"] == task["id"])
    assert row["progress_percent"] == 50 and row["completed_spots"] == 1
    assert row["members_count"] == 2 and row["active_members"] == 1
    spot_pub = next(item for item in analytics["spot_stats"] if item["spot_id"] == pub["id"])
    assert spot_pub["assigned_tasks"] >= 1 and spot_pub["completed_tasks"] >= 1
    assert 0 <= spot_pub["completion_rate"] <= 100
    assert client.get("/api/admin/tasks/analytics").status_code == 401


def test_v17_fair_rule_evaluation_roster_and_template(client, task_workspace, admin_headers, app):
    """v1.7：至少 N 人同站打卡才达标、教师量规评语、应到名单核对、云端任务模板。"""
    task = task_workspace["create"](min_active_members=2)
    pub = task_workspace["sample_spots"]["published"]
    code = task["join_code"]
    assert task["min_active_members"] == 2
    assert client.post("/api/tasks/join", json={"code": code}, headers=_h(DEVICE_A)).status_code == 200
    assert (
        client.post(
            "/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_A)
        ).status_code
        == 200
    )
    detail = client.get(f"/api/admin/tasks/{task['id']}", headers=admin_headers).get_json()["data"]
    first = next(spot for spot in detail["spots"] if spot["id"] == pub["id"])
    assert first["done"] is True and first["qualified"] is False and first["stamped_count"] == 1
    assert detail["completed_spots"] == 0 and detail["progress_percent"] == 0
    assert client.post("/api/tasks/join", json={"code": code}, headers=_h(DEVICE_B)).status_code == 200
    assert (
        client.post(
            "/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_B)
        ).status_code
        == 200
    )
    detail = client.get(f"/api/admin/tasks/{task['id']}", headers=admin_headers).get_json()["data"]
    first = next(spot for spot in detail["spots"] if spot["id"] == pub["id"])
    assert first["qualified"] is True and first["stamped_count"] == 2 and detail["completed_spots"] == 1
    assert detail["progress_percent"] == 50
    assert (
        client.put(
            f"/api/admin/tasks/{task['id']}",
            json={
                "title": task["title"],
                "group_name": task["group_name"],
                "spot_ids": [pub["id"], task_workspace["sample_spots"]["empty"]["id"]],
                "deadline": "2099-12-31 23:59:59",
                "min_active_members": 10,
            },
            headers=admin_headers,
        ).status_code
        == 400
    )

    evaluation = client.put(
        f"/api/admin/tasks/{task['id']}/evaluation",
        json={
            "teacher_comment": "两人协作完成了第一站，继续保持。",
            "rubric": {"participation": 5, "completion": 4, "inquiry": 4, "collaboration": 5},
        },
        headers=admin_headers,
    )
    assert evaluation.status_code == 200
    assert evaluation.get_json()["data"]["rubric"]["collaboration"] == 5
    assert (
        client.put(
            f"/api/admin/tasks/{task['id']}/evaluation",
            json={"teacher_comment": "x", "rubric": {"participation": 6}},
            headers=admin_headers,
        ).status_code
        == 400
    )
    nickname = detail["members"][0]["nickname"]
    roster = client.put(
        f"/api/admin/tasks/{task['id']}/roster",
        json={"names": [nickname, "未到同学", "未到同学"]},
        headers=admin_headers,
    )
    assert roster.status_code == 200
    roster_data = roster.get_json()["data"]
    assert roster_data["names"] == [nickname, "未到同学"]
    assert roster_data["missing"] == ["未到同学"]
    detail = client.get(f"/api/admin/tasks/{task['id']}", headers=admin_headers).get_json()["data"]
    assert detail["evaluation"]["teacher_comment"].startswith("两人协作")
    assert detail["roster"]["missing"] == ["未到同学"]

    template = client.post(
        "/api/admin/task-templates",
        json={
            "name": "__TEST__模板-公平规则",
            "title": "云端模板标题",
            "group_name": "第 2 组",
            "template": "custom",
            "spot_ids": [pub["id"]],
            "deadline": "2099-12-31 23:59:59",
        },
        headers=admin_headers,
    )
    assert template.status_code == 200
    template_id = template.get_json()["data"]["id"]
    listed = client.get("/api/admin/task-templates", headers=admin_headers).get_json()["data"]["list"]
    assert any(item["id"] == template_id for item in listed)
    assert client.delete(f"/api/admin/task-templates/{template_id}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/admin/task-templates/{template_id}", headers=admin_headers).status_code == 404
    analytics = client.get("/api/admin/tasks/analytics", headers=admin_headers).get_json()["data"]
    assert "participation_board" in analytics and "growth_board" in analytics
    assert any(item["id"] == task["id"] for item in analytics["growth_board"])
