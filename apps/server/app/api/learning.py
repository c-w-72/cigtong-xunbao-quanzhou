"""学习数据上云（v1.7）：小测成绩与行前预习记录、教师端小测分析。"""

from __future__ import annotations

from flask import Blueprint

from ..auth import admin_required, current_user, device_required
from ..errors import BizError
from ..repositories import quiz_attempts as quiz_repo
from ..repositories import spots as spot_repo
from ..response import ok
from ..utils import json_body

learning_bp = Blueprint("learning", __name__)


@learning_bp.post("/quiz-attempts")
@device_required(write=True)
def create_quiz_attempt():
    """POST /api/quiz-attempts：保存一轮小测/行前预习（不信任客户端最佳值，由后端累计）。"""
    data = json_body()
    errors: list[dict] = []
    kind = str(data.get("kind") or "quiz").strip()
    if kind not in ("quiz", "pretrip"):
        errors.append({"field": "kind", "message": "只能是 quiz 或 pretrip"})
    raw_spot = data.get("spot_id")
    spot_id: int | None = None
    if raw_spot not in (None, "", 0, "0"):
        if isinstance(raw_spot, bool):
            errors.append({"field": "spot_id", "message": "必须是正整数"})
        else:
            try:
                spot_id = int(raw_spot)
                if spot_id <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                errors.append({"field": "spot_id", "message": "必须是正整数"})
    total = data.get("total")
    correct = data.get("correct")
    try:
        total_int = int(total)
        correct_int = int(correct)
        if isinstance(total, bool) or isinstance(correct, bool):
            raise ValueError
    except (TypeError, ValueError):
        errors.append({"field": "correct", "message": "correct/total 必须是整数"})
        total_int = correct_int = 0
    else:
        if not 1 <= total_int <= 20:
            errors.append({"field": "total", "message": "题数应在 1—20 之间"})
        if not 0 <= correct_int <= total_int:
            errors.append({"field": "correct", "message": "答对数不能超过总题数"})
    if errors:
        raise BizError(400, "参数错误", errors=errors)
    spot_name = str(data.get("spot_name") or "").strip()[:100]
    if spot_id is not None:
        spot = spot_repo.get_any(spot_id)
        if not spot:
            raise BizError(404, "点位不存在")
        spot_name = spot["name"]
    answers = data.get("answers") if isinstance(data.get("answers"), list) else []
    attempt_id = quiz_repo.create(
        user_id=current_user()["id"],
        spot_id=spot_id,
        spot_name=spot_name or ("行前预习" if kind == "pretrip" else "研学小测"),
        kind=kind,
        correct=correct_int,
        total=total_int,
        answers=answers[:20],
    )
    stats = quiz_repo.stats_for_user(current_user()["id"])
    return ok({"id": attempt_id, "stats": stats})


@learning_bp.get("/quiz-attempts/mine")
@device_required()
def my_quiz_attempts():
    """GET /api/quiz-attempts/mine：云端小测统计（跨设备）+ 最近记录。"""
    user_id = current_user()["id"]
    return ok(
        {
            "stats": quiz_repo.stats_for_user(user_id),
            "recent": quiz_repo.recent(user_id, 20),
        }
    )


@learning_bp.get("/admin/quiz-analytics")
@admin_required
def admin_quiz_analytics():
    """GET /api/admin/quiz-analytics：教师端小测总览/分点位正确率/学生榜。"""
    return ok(quiz_repo.admin_summary(12))


@learning_bp.get("/review/wrong-questions")
@device_required()
def wrong_question_book():
    """GET /api/review/wrong-questions：我的错题本 + 个性化复习计划。"""
    return ok(quiz_repo.wrong_questions(current_user()["id"]))
