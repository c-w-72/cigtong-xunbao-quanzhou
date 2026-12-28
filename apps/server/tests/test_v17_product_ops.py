"""v1.7 产品优化后端回归：观察笔记/照片、小测上云、AI 可观测性。"""

from __future__ import annotations

import base64
import io

import pytest
from app.config import settings
from app.db import execute, fetch_one
from app.repositories import ai_metrics

DEVICE_V17 = "77777777-7777-4777-8777-777777777771"
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _h(device: str = DEVICE_V17) -> dict:
    return {"X-Device-Id": device}


def _cleanup(app) -> None:
    with app.app_context():
        row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (DEVICE_V17,))
        if row:
            user_id = row["id"]
            for table in ("study_task_member", "study_share", "study_report_feedback"):
                if table == "study_share":
                    execute("DELETE FROM study_share WHERE scope = 'personal' AND owner_id = %s", (user_id,))
                elif table == "study_report_feedback":
                    execute("DELETE FROM study_report_feedback WHERE scope = 'personal' AND owner_id = %s", (user_id,))
                else:
                    execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,))
            for table in ("checkin", "favorite", "chat_log"):
                execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,))
            # quiz_attempt 对 user 是 ON DELETE CASCADE
            execute("DELETE FROM `user` WHERE id = %s", (user_id,))
        execute("DELETE FROM ai_call_metric WHERE note LIKE %s", ("__TEST__v17%",))


@pytest.fixture(autouse=True)
def clean_v17(app, sample_spots):
    _cleanup(app)
    yield
    _cleanup(app)


def test_checkin_note_and_photo_upload(client, sample_spots, app):
    """打卡观察笔记/照片：照片上传四道关、note 长度校验、mine 可读回。"""
    spot = sample_spots["published"]
    assert client.post("/api/checkins/photo", headers=_h()).status_code == 400
    upload = client.post(
        "/api/checkins/photo",
        data={"file": (io.BytesIO(TINY_PNG), "observe.png")},
        headers=_h(),
        content_type="multipart/form-data",
    )
    assert upload.status_code == 200, upload.get_json()
    photo_url = upload.get_json()["data"]["url"]
    try:
        bad_note = client.post(
            "/api/checkins",
            json={"spot_id": spot["id"], "lat": 24.9, "lng": 118.6, "note": "长" * 501},
            headers=_h(),
        )
        assert bad_note.status_code == 400
        bad_photo = client.post(
            "/api/checkins",
            json={"spot_id": spot["id"], "lat": 24.9, "lng": 118.6, "photo": "https://evil.example/x.png"},
            headers=_h(),
        )
        assert bad_photo.status_code == 400
        created = client.post(
            "/api/checkins",
            json={
                "spot_id": spot["id"],
                "lat": 24.9,
                "lng": 118.6,
                "note": "  发现石桥的石板上有牡蛎壳，原来这就是种蛎固基。 ",
                "photo": photo_url,
            },
            headers=_h(),
        )
        assert created.status_code == 200, created.get_json()
        body = created.get_json()["data"]
        assert body["note"].startswith("发现石桥") and body["photo"] == photo_url
        mine = client.get("/api/checkins/mine", headers=_h()).get_json()["data"]
        assert mine["list"][0]["note"].startswith("发现石桥")
        assert mine["list"][0]["photo"] == photo_url
    finally:
        try:
            target = settings.upload_dir / photo_url.removeprefix("/uploads/")
            target.unlink(missing_ok=True)
        except OSError:
            pass


def test_quiz_attempts_cloud_analytics(client, sample_spots, admin_headers):
    """小测上云：行前/点位 attempts 校验、最佳成绩由后端聚合、教师端分点位正确率。"""
    spot = sample_spots["published"]
    assert client.post("/api/quiz-attempts", json={"correct": 1, "total": 3}).status_code == 400
    first = client.post(
        "/api/quiz-attempts",
        json={"spot_id": spot["id"], "kind": "pretrip", "correct": 2, "total": 3, "answers": [{"picked": 1}]},
        headers=_h(),
    )
    assert first.status_code == 200, first.get_json()
    assert first.get_json()["data"]["stats"]["attempts"] == 1
    assert first.get_json()["data"]["stats"]["best_text"] == "2/3"
    second = client.post(
        "/api/quiz-attempts",
        json={"spot_id": spot["id"], "kind": "quiz", "correct": 1, "total": 3},
        headers=_h(),
    )
    assert second.status_code == 200
    stats = client.get("/api/quiz-attempts/mine", headers=_h()).get_json()["data"]
    assert stats["stats"]["attempts"] == 2 and stats["stats"]["best_correct"] == 2
    assert stats["stats"]["total_correct"] == 3 and stats["stats"]["total_questions"] == 6
    assert stats["stats"]["source"] == "server" and str(spot["id"]) in stats["stats"]["spots"]
    assert len(stats["recent"]) == 2 and stats["recent"][0]["kind"] == "quiz"
    assert (
        client.post(
            "/api/quiz-attempts", json={"correct": 4, "total": 3}, headers=_h()
        ).status_code
        == 400
    )
    assert client.post("/api/quiz-attempts", json={"correct": 1, "total": 3}).status_code == 400
    assert client.get("/api/quiz-attempts/mine").status_code == 400
    analytics = client.get("/api/admin/quiz-analytics", headers=admin_headers).get_json()["data"]
    assert analytics["overview"]["attempts"] >= 2
    spot_row = next(item for item in analytics["by_spot"] if item["spot_id"] == spot["id"])
    assert spot_row["attempts"] >= 2 and 0 <= spot_row["accuracy"] <= 100
    assert any(item["nickname"] for item in analytics["by_student"])
    assert client.get("/api/admin/quiz-analytics").status_code == 401


def test_ai_metrics_api(client, admin_headers, app):
    """AI 可观测性接口：调用记录汇总为总体成功率、平均耗时、Token 与按类型明细。"""
    with app.app_context():
        ai_metrics.record(
            kind="quiz", ok=True, latency_ms=120, tokens=300, provider="openai-compatible", model="test", note="__TEST__v17 ok"
        )
        ai_metrics.record(
            kind="route", ok=False, latency_ms=80, tokens=0, provider="openai-compatible", model="test", note="__TEST__v17 fail"
        )
    data = client.get("/api/admin/ai-metrics?days=7", headers=admin_headers).get_json()["data"]
    assert data["days"] == 7
    assert data["overall"]["calls"] >= 2 and data["overall"]["tokens"] >= 300
    kinds = {item["kind"]: item for item in data["by_kind"]}
    assert kinds["quiz"]["calls"] >= 1 and kinds["quiz"]["ok_count"] >= 1
    assert kinds["route"]["failed_count"] >= 1
    assert len(data["recent"]) >= 2
    assert client.get("/api/admin/ai-metrics").status_code == 401
    # 非法 days 回落为 7，不抛错
    fallback = client.get("/api/admin/ai-metrics?days=abc", headers=admin_headers)
    assert fallback.status_code == 200 and fallback.get_json()["data"]["days"] == 7
