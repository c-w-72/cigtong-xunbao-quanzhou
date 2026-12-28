"""v1.6 研学报告与公开分享页回归（study_share / 模板回退 / 脱敏）。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from app import ai
from app.db import execute, fetch_one
from app.repositories import reports as report_repo

DEVICE_P = "66666666-6666-4666-8666-666666666661"


def _h(device: str) -> dict:
    return {"X-Device-Id": device}


def _cleanup() -> None:
    row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (DEVICE_P,))
    if row:
        user_id = row["id"]
        execute("DELETE FROM study_share WHERE scope = 'personal' AND owner_id = %s", (user_id,))
        execute("DELETE FROM study_task_member WHERE user_id = %s", (user_id,))
        execute("DELETE FROM chat_log WHERE user_id = %s", (user_id,))
        execute("DELETE FROM checkin WHERE user_id = %s", (user_id,))
        execute("DELETE FROM favorite WHERE user_id = %s", (user_id,))
        execute("DELETE FROM `user` WHERE id = %s", (user_id,))
    tasks = fetch_one("SELECT id FROM study_task WHERE title LIKE %s LIMIT 1", ("__TEST__报告任务%",))
    if tasks:
        execute("DELETE FROM study_share WHERE scope = 'group' AND owner_id = %s", (tasks["id"],))
        execute("DELETE FROM study_task WHERE id = %s", (tasks["id"],))


@pytest.fixture()
def report_workspace(app, client, admin_headers, sample_spots):
    """一条小组成员已打卡 1/2 站的任务，用于报告与分享页测试。"""
    with app.app_context():
        _cleanup()
    pub = sample_spots["published"]
    empty = sample_spots["empty"]
    created = client.post(
        "/api/admin/tasks",
        json={
            "title": f"__TEST__报告任务{uuid4().hex[:8]}",
            "group_name": "海丝探桥小队",
            "spot_ids": [pub["id"], empty["id"]],
            "deadline": "2099-12-31 23:59:59",
        },
        headers=admin_headers,
    )
    assert created.status_code == 200, created.get_json()
    task = created.get_json()["data"]
    assert (
        client.post("/api/tasks/join", json={"code": task["join_code"]}, headers=_h(DEVICE_P)).status_code
        == 200
    )
    assert (
        client.post(
            "/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_P)
        ).status_code
        == 200
    )
    yield {"task": task, "spots": sample_spots}
    with app.app_context():
        _cleanup()


def test_group_report_share_snapshot_and_public_page(client, report_workspace, monkeypatch, app):
    """AI 未配置→规则模板；分享页免登录只读、可刷新复用 token；页面脱敏。"""
    monkeypatch.setattr(ai, "configured", lambda: False)
    task = report_workspace["task"]
    headers = report_workspace.get("admin_headers") or {}
    assert client.post(f"/api/admin/tasks/{task['id']}/report").status_code == 401
    # admin_headers 从 conftest 取；直接通过 fixture 不传时用默认管理员登录
    login = client.post("/api/admin/login", json={"username": "admin", "password": "Admin@123456"})
    assert login.status_code == 200
    auth = {"Authorization": f"Bearer {login.get_json()['data']['token']}"}
    headers.update(auth)
    report_resp = client.post(f"/api/admin/tasks/{task['id']}/report", headers=headers)
    assert report_resp.status_code == 200
    report = report_resp.get_json()["data"]
    assert report["kind"] == "group" and report["generated_by"] == "template"
    assert report["facts"]["group_name"] == "海丝探桥小队"
    assert report["facts"]["completed_spots"] == 1 and report["facts"]["progress_percent"] == 50
    assert report["facts"]["completed_spot_names"] == [report_workspace["spots"]["published"]["name"]]
    assert len(report["highlights"]) >= 2 and len(report["suggestions"]) >= 2
    assert DEVICE_P not in report_resp.get_data(as_text=True)
    assert client.post("/api/admin/tasks/999999999/report", headers=headers).status_code == 404

    shared = client.post(
        f"/api/admin/tasks/{task['id']}/share", json={"report": report}, headers=headers
    )
    assert shared.status_code == 200
    data = shared.get_json()["data"]
    token = data["token"]
    assert len(token) == 32 and data["refreshed"] is False
    assert data["url"].endswith(f"/api/share/{token}")
    again = client.post(
        f"/api/admin/tasks/{task['id']}/share", json={"report": report}, headers=headers
    ).get_json()["data"]
    assert again["token"] == token and again["refreshed"] is True

    page = client.get(f"/api/share/{token}")
    assert page.status_code == 200 and page.mimetype == "text/html"
    html = page.get_data(as_text=True)
    assert "小组研学报告" in html and "海丝探桥小队" in html and "50%" in html
    assert report["summary"][:18] in html
    assert report_workspace["spots"]["published"]["name"] in html
    assert DEVICE_P not in html and "device_id" not in html
    assert client.get("/api/share/not-a-token").status_code == 404
    assert client.get("/api/share/" + "0" * 32).status_code == 404
    with app.app_context():
        saved = report_repo.get_by_owner("group", task["id"])
        assert saved and saved["token"] == token and saved["payload"]["scope"] == "group"


def test_group_report_ai_path_and_failure_fallback(client, report_workspace, monkeypatch):
    """AI 配置齐全时走模型输出；AI 异常或非法返回自动回退规则模板并给出提示。"""
    task = report_workspace["task"]
    login = client.post("/api/admin/login", json={"username": "admin", "password": "Admin@123456"})
    headers = {"Authorization": f"Bearer {login.get_json()['data']['token']}"}
    monkeypatch.setattr(ai, "configured", lambda: True)
    monkeypatch.setattr(ai, "check_rate_limit", lambda key: None)
    monkeypatch.setattr(
        ai,
        "generate_report",
        lambda kind, facts: {
            "title": "模型生成的小组报告",
            "summary": "这是一段由模型根据真实打卡进度生成的报告正文。",
            "highlights": ["亮点一", "亮点二"],
            "suggestions": ["建议一", "建议二"],
        },
    )
    ok_resp = client.post(f"/api/admin/tasks/{task['id']}/report", headers=headers)
    assert ok_resp.status_code == 200
    data = ok_resp.get_json()["data"]
    assert data["generated_by"] == "ai" and data["title"] == "模型生成的小组报告"
    assert data["provider"] == ai.PROVIDER_NAME and data["notice"] == ""

    def broken(kind, facts):
        raise ValueError("bad json")

    monkeypatch.setattr(ai, "generate_report", broken)
    fallback = client.post(f"/api/admin/tasks/{task['id']}/report", headers=headers).get_json()["data"]
    assert fallback["generated_by"] == "template"
    assert fallback["provider"] == "rule-based"
    assert "规则模板" in fallback["notice"]
    assert fallback["facts"]["completed_spots"] == 1


def test_personal_report_and_public_share(client, report_workspace, monkeypatch, app):
    """个人成长报告聚合真实打卡/收藏/任务 + 本地小测摘要；公开分享页脱敏可刷新。"""
    monkeypatch.setattr(ai, "configured", lambda: False)
    assert client.post("/api/reports/personal", json={}).status_code == 400
    quiz = {"attempts": 2, "bestCorrect": 2, "bestTotal": 3, "totalCorrect": 4}
    resp = client.post("/api/reports/personal", json={"quiz": quiz}, headers=_h(DEVICE_P))
    assert resp.status_code == 200, resp.get_json()
    report = resp.get_json()["data"]
    assert report["kind"] == "personal" and report["generated_by"] == "template"
    facts = report["facts"]
    assert facts["stamp_count"] == 1 and facts["checkin_records"] >= 1
    assert facts["quiz"]["best_text"] == "2/3" and facts["quiz"]["attempts"] == 2
    assert facts["quiz"]["total_correct"] == 4 and facts["quiz"]["total_questions"] == 6
    assert facts["stamped_spots"][0]["name"] == report_workspace["spots"]["published"]["name"]
    assert DEVICE_P not in resp.get_data(as_text=True)

    shared = client.post(
        "/api/reports/personal/share",
        json={"quiz": quiz, "report": report},
        headers=_h(DEVICE_P),
    )
    assert shared.status_code == 200
    data = shared.get_json()["data"]
    token = data["token"]
    assert len(token) == 32 and data["url"].endswith(f"/api/share/{token}")
    page = client.get(f"/api/share/{token}")
    assert page.status_code == 200 and page.mimetype == "text/html"
    html = page.get_data(as_text=True)
    assert "个人研学成长报告" in html and "2/3" in html
    assert report_workspace["spots"]["published"]["name"] in html
    assert DEVICE_P not in html and "device_id" not in html
    with app.app_context():
        saved = report_repo.get_by_owner("personal", report_repo.get_by_token(token)["owner_id"])
        assert saved and saved["scope"] == "personal"

    # 非法/极端小测值会被规范化，不抛 500
    empty_quiz = client.post(
        "/api/reports/personal",
        json={"quiz": {"attempts": -5, "bestCorrect": True, "bestTotal": 99}},
        headers=_h(DEVICE_P),
    ).get_json()["data"]["facts"]["quiz"]
    assert empty_quiz["attempts"] == 0 and empty_quiz["best_text"] == "尚未完成小测"


def test_share_privacy_evaluation_feedback_and_revoke(client, report_workspace, monkeypatch):
    """v1.7：分享有效期/访问计数/撤回与重新生成；教师量规随报告展示；AI 报告反馈。"""
    monkeypatch.setattr(ai, "configured", lambda: False)
    task = report_workspace["task"]
    login = client.post("/api/admin/login", json={"username": "admin", "password": "Admin@123456"})
    headers = {"Authorization": f"Bearer {login.get_json()['data']['token']}"}
    evaluation = client.put(
        f"/api/admin/tasks/{task['id']}/evaluation",
        json={
            "teacher_comment": "两位同学分工清楚，开元寺一站记录详尽。",
            "rubric": {"participation": 5, "completion": 4, "inquiry": 4, "collaboration": 5},
        },
        headers=headers,
    )
    assert evaluation.status_code == 200
    report = client.post(f"/api/admin/tasks/{task['id']}/report", headers=headers).get_json()["data"]
    shared = client.post(
        f"/api/admin/tasks/{task['id']}/share",
        json={"report": report, "expires_days": 7},
        headers=headers,
    )
    assert shared.status_code == 200
    first = shared.get_json()["data"]
    token = first["token"]
    assert first["expires_at"] and first["view_count"] == 0 and first["revoked"] is False
    assert first["evaluation"]["rubric"]["collaboration"] == 5
    page = client.get(f"/api/share/{token}")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "教师评价量规" in html and "两位同学分工清楚" in html
    info = client.get(f"/api/admin/tasks/{task['id']}/share", headers=headers).get_json()["data"]
    assert info["exists"] is True and info["view_count"] == 1 and info["last_view_time"]
    feedback = client.post(
        f"/api/admin/tasks/{task['id']}/report/feedback",
        json={"helpful": True, "reason": "数据准确"},
        headers=headers,
    )
    assert feedback.status_code == 200
    assert feedback.get_json()["data"]["summary"]["helpful"] == 1
    assert (
        client.post(
            f"/api/admin/tasks/{task['id']}/report/feedback",
            json={"helpful": "yes"},
            headers=headers,
        ).status_code
        == 400
    )
    revoked = client.post(f"/api/admin/tasks/{task['id']}/share/revoke", headers=headers)
    assert revoked.status_code == 200 and revoked.get_json()["data"]["revoked"] is True
    assert client.get(f"/api/share/{token}").status_code == 410
    assert (
        client.post(
            f"/api/admin/tasks/{task['id']}/share",
            json={"report": report, "expires_days": 999},
            headers=headers,
        ).status_code
        == 400
    )
    regenerated = client.post(
        f"/api/admin/tasks/{task['id']}/share",
        json={"report": report, "expires_days": 0},
        headers=headers,
    ).get_json()["data"]
    assert regenerated["token"] != token and regenerated["expires_at"] is None
    assert regenerated["revoked"] is False and regenerated["view_count"] == 0
    assert client.get(f"/api/share/{regenerated['token']}").status_code == 200

    personal = client.post(
        "/api/reports/personal",
        json={"quiz": {"attempts": 1, "bestCorrect": 1, "bestTotal": 3}},
        headers=_h(DEVICE_P),
    ).get_json()["data"]
    pshare = client.post(
        "/api/reports/personal/share",
        json={"report": personal, "expires_days": 7},
        headers=_h(DEVICE_P),
    ).get_json()["data"]
    ptoken = pshare["token"]
    assert pshare["expires_at"] and pshare["view_count"] == 0
    assert client.get(f"/api/share/{ptoken}").status_code == 200
    pinfo = client.get("/api/reports/personal/share", headers=_h(DEVICE_P)).get_json()["data"]
    assert pinfo["exists"] is True and pinfo["view_count"] == 1
    assert (
        client.post(
            "/api/reports/personal/feedback", json={"helpful": False, "reason": "希望更具体"}, headers=_h(DEVICE_P)
        ).json["data"]["summary"]["total"]
        == 1
    )
    assert client.post("/api/reports/personal/share/revoke", headers=_h(DEVICE_P)).status_code == 200
    assert client.get(f"/api/share/{ptoken}").status_code == 410
