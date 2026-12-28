"""v1.8 产品化后端回归：跨设备绑定、笔记作品墙、错题本、任务治理/导出/周报。"""

from __future__ import annotations

import pytest
from app.db import execute

DEVICE_A = "88888888-8888-4888-8888-888888888881"
DEVICE_B = "88888888-8888-4888-8888-888888888882"
DEVICE_C = "88888888-8888-4888-8888-888888888883"


def _h(device: str) -> dict:
    return {"X-Device-Id": device}


def _cleanup_users(app) -> None:
    from app.db import fetch_all

    # 逐个按 device 归属查候选并清理（测试只写档案/打卡/小测，不留复杂关联）
    with app.app_context():
        for device in (DEVICE_A, DEVICE_B, DEVICE_C):
            rows = fetch_all(
                "SELECT DISTINCT u.id FROM `user` u LEFT JOIN user_device d ON d.user_id = u.id "
                "WHERE u.device_id = %s OR d.device_id = %s",
                (device, device),
            )
            for user_id in {int(row["id"]) for row in rows}:
                for table in ("checkin", "favorite", "chat_log", "quiz_attempt", "study_task_member"):
                    execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,))
                execute("DELETE FROM note_feedback WHERE author_type = 'student' AND author_id = %s", (user_id,))
                execute("DELETE FROM user_device WHERE user_id = %s", (user_id,))
                execute("DELETE FROM `user` WHERE id = %s", (user_id,))


@pytest.fixture(autouse=True)
def clean_v18(app, sample_spots):
    _cleanup_users(app)
    yield
    _cleanup_users(app)
    with app.app_context():
        execute("DELETE FROM admin_audit_log WHERE path LIKE %s", ("/api/admin/tasks/8%",))
        execute("DELETE FROM admin_audit_log WHERE path LIKE %s", ("/api/admin/notes/%",))
        execute("DELETE FROM study_task WHERE title LIKE %s", ("__TEST__v18%",))


def test_cross_device_bind_code_and_conflict(client, sample_spots, app):
    """跨设备绑定码：新设备继承同一学习档案；有学习记录的设备拒绝静默合并；可解绑回新档案。"""
    assert client.put("/api/me", json={"nickname": "绑定测试A"}, headers=_h(DEVICE_A)).status_code == 200
    code = client.get("/api/me/bind-code", headers=_h(DEVICE_A)).get_json()["data"]["code"]
    assert len(code) == 8 and code.isalnum()
    assert client.get("/api/me/bind-code", headers=_h(DEVICE_A)).get_json()["data"]["code"] == code

    # 设备 B 尚无学习数据：可直接绑定到 A 的档案
    assert client.put("/api/me", json={"nickname": "临时B"}, headers=_h(DEVICE_B)).status_code == 200
    bound = client.post("/api/me/bind", json={"code": code.lower()}, headers=_h(DEVICE_B))
    assert bound.status_code == 200, bound.get_json()
    assert bound.get_json()["data"]["nickname"] == "绑定测试A"
    assert client.get("/api/me", headers=_h(DEVICE_B)).get_json()["data"]["nickname"] == "绑定测试A"
    assert client.get("/api/me/bind-code", headers=_h(DEVICE_B)).get_json()["data"]["code"] == code
    assert client.post("/api/me/bind", json={"code": "ZZZZZZZZ"}, headers=_h(DEVICE_B)).status_code == 404

    # 设备 C 已有学习记录：拒绝绑定（409），避免静默丢失
    pub = sample_spots["published"]
    assert client.post("/api/me/bind", json={"code": code}, headers=_h(DEVICE_C)).status_code in (200, 404)
    # 绑定动作已把空档案 C 合并；重新造一个 C 设备的新档案来验证冲突
    assert client.post("/api/me/detach", headers=_h(DEVICE_C)).status_code == 200
    assert (
        client.post(
            "/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_C)
        ).status_code
        == 200
    )
    conflict = client.post("/api/me/bind", json={"code": code}, headers=_h(DEVICE_C))
    assert conflict.status_code == 409 and "无法直接绑定" in conflict.get_json()["message"]

    # 设备 B 解绑 → 新空白档案；原档案仍可用绑定码重新绑定
    detached = client.post("/api/me/detach", headers=_h(DEVICE_B))
    assert detached.status_code == 200 and detached.get_json()["data"]["nickname"] == "研学同学"
    assert client.get("/api/me", headers=_h(DEVICE_B)).get_json()["data"]["nickname"] == "研学同学"
    rebound = client.post("/api/me/bind", json={"code": code}, headers=_h(DEVICE_B))
    assert rebound.status_code == 200 and rebound.get_json()["data"]["nickname"] == "绑定测试A"
    # A 的主设备仍然保持有效
    assert client.get("/api/me", headers=_h(DEVICE_A)).get_json()["data"]["nickname"] == "绑定测试A"
    # 清理时防止随机 device_id 残留：删除时由 fixture 通过映射清理


def test_notes_wall_like_comment_feature_and_audit(client, sample_spots, admin_headers, app):
    """观察笔记墙：学生点赞/评论，教师点评与设为优秀；后台写操作自动进入审计日志。"""
    pub = sample_spots["published"]
    note = "我在桥边看到好多蛎壳，讲解词说的种蛎固基是真的！"
    created = client.post(
        "/api/checkins",
        json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6, "note": note},
        headers=_h(DEVICE_A),
    )
    assert created.status_code == 200
    note_id = created.get_json()["data"]["id"]
    wall = client.get("/api/notes/wall", headers=_h(DEVICE_B)).get_json()["data"]
    row = next(item for item in wall["list"] if item["id"] == note_id)
    assert row["note"] == note and row["like_count"] == 0 and row["featured"] is False
    liked = client.post(f"/api/notes/{note_id}/like", headers=_h(DEVICE_B))
    assert liked.status_code == 200 and liked.get_json()["data"]["like_count"] == 1
    assert client.get("/api/notes/wall", headers=_h(DEVICE_B)).get_json()["data"]["list"][0]["liked_by_me"] is True
    assert client.post(f"/api/notes/{note_id}/comments", json={"content": "这个发现很棒！"}, headers=_h(DEVICE_B)).status_code == 200
    assert client.post(f"/api/notes/{note_id}/comments", json={"content": ""}, headers=_h(DEVICE_B)).status_code == 400
    admin_list = client.get("/api/admin/notes?keyword=蛎壳", headers=admin_headers).get_json()["data"]
    assert any(item["id"] == note_id for item in admin_list["list"])
    assert client.post(f"/api/admin/notes/{note_id}/feature", json={"featured": True}, headers=admin_headers).status_code == 200
    teacher_comment = client.post(
        f"/api/admin/notes/{note_id}/comments",
        json={"content": "观察细致，能联系讲解词，值得全班学习！"},
        headers=admin_headers,
    )
    assert teacher_comment.status_code == 200 and teacher_comment.get_json()["data"]["author_type"] == "teacher"
    wall2 = client.get("/api/notes/wall", headers=_h(DEVICE_B)).get_json()["data"]["list"]
    row2 = next(item for item in wall2 if item["id"] == note_id)
    assert row2["featured"] is True and row2["comment_count"] >= 2
    assert any(c["author_type"] == "teacher" for c in row2["comments"])
    unliked = client.delete(f"/api/notes/{note_id}/like", headers=_h(DEVICE_B))
    assert unliked.status_code == 200 and unliked.get_json()["data"]["like_count"] == 0
    # 审计：管理员写操作自动记录，无需业务代码手工调用
    logs = client.get("/api/admin/audit-logs?page_size=100", headers=admin_headers).get_json()["data"]
    paths = {item["path"] for item in logs["list"]}
    assert f"/api/admin/notes/{note_id}/feature" in paths
    assert f"/api/admin/notes/{note_id}/comments" in paths
    assert all(item["admin_name"] for item in logs["list"])
    assert client.get("/api/admin/audit-logs").status_code == 401


def test_wrong_questions_and_clear_data(client, sample_spots, app):
    """错题本：云端小测含题目明细后提取错题；清除学习数据后记录归零。"""
    pub = sample_spots["published"]
    answers = [
        {"q": "洛阳桥最早建于哪个朝代？", "options": ["唐代", "北宋", "元代", "明代"], "picked": 0, "answer": 1, "explain": "洛阳桥始建于北宋。"},
        {"q": "种蛎固基用的是什么？", "options": ["牡蛎", "糯米", "铁钉", "松木"], "picked": 0, "answer": 0, "explain": "利用牡蛎壳固结桥基。"},
        {"q": "洛阳桥位于哪里？", "options": ["泉州洛阳江入海口", "长江口", "珠江口", "钱塘江"], "picked": 1, "answer": 0, "explain": "位于泉州洛阳江入海口。"},
    ]
    saved = client.post(
        "/api/quiz-attempts",
        json={"spot_id": pub["id"], "kind": "quiz", "correct": 1, "total": 3, "answers": answers},
        headers=_h(DEVICE_A),
    )
    assert saved.status_code == 200
    book = client.get("/api/review/wrong-questions", headers=_h(DEVICE_A)).get_json()["data"]
    assert book["count"] == 2 and len(book["spots"]) == 1
    assert book["spots"][0]["spot_id"] == pub["id"] and book["spots"][0]["wrong_count"] == 2
    assert {item["answer"] for item in book["questions"]} == {0, 1}
    assert all("q" not in item for item in book["questions"])
    assert any(book["spots"][0]["spot_name"] in line for line in book["review_plan"])
    assert client.get("/api/review/wrong-questions").status_code == 400
    # 打卡 + 收藏后一键清除学习数据
    assert client.post("/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6}, headers=_h(DEVICE_A)).status_code == 200
    assert client.post("/api/favorites", json={"spot_id": pub["id"]}, headers=_h(DEVICE_A)).status_code == 200
    cleared = client.post("/api/me/clear-learning-data", headers=_h(DEVICE_A))
    assert cleared.status_code == 200 and cleared.get_json()["data"]["cleared"] is True
    assert client.get("/api/checkins/mine", headers=_h(DEVICE_A)).get_json()["data"]["total"] == 0
    assert client.get("/api/favorites", headers=_h(DEVICE_A)).get_json()["data"]["total"] == 0
    assert client.get("/api/review/wrong-questions", headers=_h(DEVICE_A)).get_json()["data"]["count"] == 0


def test_task_class_term_export_weekly_report_and_archive(client, sample_spots, admin_headers, app):
    """班级/学期字段、成绩表 CSV、班级周报、按学期归档。"""
    pub, empty = sample_spots["published"], sample_spots["empty"]
    term = "2099测试学期"
    created = client.post(
        "/api/admin/tasks",
        json={
            "title": "__TEST__v18任务",
            "group_name": "高二(2)班第 1 组",
            "class_name": "高二(2)班",
            "term": term,
            "spot_ids": [pub["id"], empty["id"]],
            "deadline": "2099-12-31 23:59:59",
        },
        headers=admin_headers,
    )
    assert created.status_code == 200, created.get_json()
    task = created.get_json()["data"]
    assert task["class_name"] == "高二(2)班" and task["term"] == term
    assert client.post("/api/tasks/join", json={"code": task["join_code"]}, headers=_h(DEVICE_A)).status_code == 200
    assert client.post("/api/checkins", json={"spot_id": pub["id"], "lat": 24.9, "lng": 118.6, "note": "现场观察"}, headers=_h(DEVICE_A)).status_code == 200
    assert client.put(f"/api/admin/tasks/{task['id']}/evaluation", json={"teacher_comment": "继续保持", "rubric": {"participation": 5}}, headers=admin_headers).status_code == 200
    exported = client.get(f"/api/admin/tasks/{task['id']}/export", headers=admin_headers)
    assert exported.status_code == 200 and "text/csv" in exported.headers["Content-Type"]
    text = exported.get_data(as_text=True)
    assert "\ufeff小组,任务标题,学期,班级" in text
    assert "高二(2)班" in text and "继续保持" in text and "小测正确率(%)" in text
    assert "attachment" in exported.headers["Content-Disposition"]
    report = client.get("/api/admin/weekly-report", headers=admin_headers)
    assert report.status_code == 200
    data = report.get_json()["data"]
    assert data["summary"] and data["weekly"]["checkins"] >= 1
    assert any(group["group_name"] == "高二(2)班第 1 组" for group in data["top_groups"])
    listed = client.get(f"/api/admin/tasks?term={term}", headers=admin_headers).get_json()["data"]
    assert listed["total"] == 1 and listed["list"][0]["id"] == task["id"]
    archived = client.post("/api/admin/tasks/archive", json={"term": term}, headers=admin_headers)
    assert archived.status_code == 200 and archived.get_json()["data"]["archived"] == 1
    after = client.get(f"/api/admin/tasks/{task['id']}", headers=admin_headers).get_json()["data"]
    assert after["status"] == 0 and after["term"] == term
    assert client.post("/api/admin/tasks/archive", json={"term": ""}, headers=admin_headers).status_code == 400
