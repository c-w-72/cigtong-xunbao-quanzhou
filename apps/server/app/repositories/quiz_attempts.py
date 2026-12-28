"""研学小测成绩上云（quiz_attempt）：逐次保存，本地 localStorage 仍作离线/证书快照。"""

from __future__ import annotations

import json
from typing import Any

from ..db import fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time


def create(
    *,
    user_id: int,
    spot_id: int | None,
    spot_name: str,
    kind: str,
    correct: int,
    total: int,
    answers: list[Any] | None = None,
) -> int:
    return insert(
        "INSERT INTO quiz_attempt (user_id, spot_id, spot_name, kind, correct, total, answers_json) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (
            user_id,
            spot_id,
            spot_name[:100],
            kind[:16],
            max(0, min(20, int(correct))),
            max(1, min(20, int(total))),
            json.dumps(answers or [], ensure_ascii=False)[:20000],
        ),
    )


def recent(user_id: int, limit: int = 20) -> list[dict]:
    rows = fetch_all(
        "SELECT id, spot_id, spot_name, kind, correct, total, create_time "
        "FROM quiz_attempt WHERE user_id = %s ORDER BY id DESC LIMIT %s",
        (user_id, max(1, min(100, int(limit)))),
    )
    return [
        {
            "id": int(row["id"]),
            "spot_id": int(row["spot_id"]) if row["spot_id"] is not None else None,
            "spot_name": row["spot_name"],
            "kind": row["kind"],
            "correct": int(row["correct"]),
            "total": int(row["total"]),
            "create_time": fmt_time(row["create_time"]),
        }
        for row in rows
    ]


def stats_for_user(user_id: int) -> dict:
    """与前端 quizStats 同口径：轮数、最佳、累计答对数、累计题数，另附分点位最佳。"""
    total = int(
        fetch_value("SELECT COUNT(*) AS c FROM quiz_attempt WHERE user_id = %s", (user_id,), 0)
        or 0
    )
    if total == 0:
        return {
            "attempts": 0,
            "best_correct": 0,
            "best_total": 0,
            "total_correct": 0,
            "total_questions": 0,
            "best_text": "尚未完成小测",
            "spots": {},
            "source": "server",
        }
    agg = fetch_one(
        "SELECT COUNT(*) AS attempts, COALESCE(SUM(correct),0) AS total_correct, "
        "       COALESCE(SUM(total),0) AS total_questions, "
        "       COALESCE(MAX(correct / GREATEST(total, 1)), 0) AS best_ratio "
        "FROM quiz_attempt WHERE user_id = %s",
        (user_id,),
    ) or {}
    best = fetch_one(
        "SELECT correct, total FROM quiz_attempt WHERE user_id = %s "
        "ORDER BY (correct / GREATEST(total, 1)) DESC, correct DESC, id ASC LIMIT 1",
        (user_id,),
    ) or {"correct": 0, "total": 0}
    attempts = int(agg.get("attempts") or 0)
    total_correct = int(agg.get("total_correct") or 0)
    total_questions = int(agg.get("total_questions") or 0)
    best_correct = int(best.get("correct") or 0)
    best_total = int(best.get("total") or 0)
    spots_rows = fetch_all(
        "SELECT spot_id, MAX(spot_name) AS spot_name, COUNT(*) AS attempts, "
        "       MAX(correct) AS best_correct, "
        "       SUBSTRING_INDEX(GROUP_CONCAT(total ORDER BY (correct / GREATEST(total,1)) DESC, correct DESC, id ASC), ',', 1) AS best_total "
        "FROM quiz_attempt WHERE user_id = %s AND spot_id IS NOT NULL "
        "GROUP BY spot_id",
        (user_id,),
    )
    spots = {
        str(row["spot_id"]): {
            "name": row["spot_name"],
            "bestCorrect": int(row["best_correct"] or 0),
            "total": int(row["best_total"] or 0),
            "attempts": int(row["attempts"] or 0),
        }
        for row in spots_rows
    }
    return {
        "attempts": attempts,
        "best_correct": best_correct,
        "best_total": best_total,
        "total_correct": total_correct,
        "total_questions": total_questions,
        "best_text": f"{best_correct}/{best_total}",
        "spots": spots,
        "source": "server",
    }


def counts_for_users(user_ids: list[int]) -> dict:
    """教师端/小组报告用：每个成员的已答题数、答对数、参与轮数。"""
    if not user_ids:
        return {}
    placeholders = ",".join(["%s"] * len(user_ids))
    rows = fetch_all(
        f"SELECT user_id, COUNT(*) AS attempts, COALESCE(SUM(correct),0) AS correct, "
        f"       COALESCE(SUM(total),0) AS total FROM quiz_attempt "
        f"WHERE user_id IN ({placeholders}) GROUP BY user_id",
        user_ids,
    )
    return {
        int(row["user_id"]): {
            "attempts": int(row["attempts"]),
            "correct": int(row["correct"]),
            "total": int(row["total"]),
        }
        for row in rows
    }


def admin_summary(limit: int = 12) -> dict:
    """教师端小测分析：总体正确率、分点位正确率、学生榜（用于学情补充）。"""
    overall = fetch_one(
        "SELECT COUNT(*) AS attempts, COUNT(DISTINCT user_id) AS students, "
        "       COALESCE(SUM(correct),0) AS correct, COALESCE(SUM(total),0) AS total "
        "FROM quiz_attempt"
    ) or {}
    attempts = int(overall.get("attempts") or 0)
    correct = int(overall.get("correct") or 0)
    total = int(overall.get("total") or 0)
    spots = fetch_all(
        "SELECT spot_id, MAX(spot_name) AS spot_name, COUNT(*) AS attempts, "
        "       COALESCE(SUM(correct),0) AS correct, COALESCE(SUM(total),0) AS total "
        "FROM quiz_attempt WHERE spot_id IS NOT NULL GROUP BY spot_id "
        "ORDER BY (SUM(correct) / GREATEST(SUM(total),1)) ASC, attempts DESC LIMIT %s",
        (max(1, min(50, int(limit))),),
    )
    students = fetch_all(
        "SELECT q.user_id, u.nickname, COUNT(*) AS attempts, "
        "       COALESCE(SUM(q.correct),0) AS correct, COALESCE(SUM(q.total),0) AS total "
        "FROM quiz_attempt q JOIN `user` u ON u.id = q.user_id "
        "GROUP BY q.user_id, u.nickname "
        "ORDER BY (SUM(q.correct) / GREATEST(SUM(q.total),1)) DESC, total DESC, attempts DESC LIMIT %s",
        (max(1, min(50, int(limit))),),
    )
    return {
        "overview": {
            "attempts": attempts,
            "students": int(overall.get("students") or 0),
            "correct": correct,
            "total": total,
            "accuracy": round(correct / total * 100) if total else 0,
        },
        "by_spot": [
            {
                "spot_id": int(row["spot_id"]),
                "spot_name": row["spot_name"],
                "attempts": int(row["attempts"] or 0),
                "accuracy": round(int(row["correct"] or 0) / max(1, int(row["total"] or 0)) * 100),
            }
            for row in spots
        ],
        "by_student": [
            {
                "user_id": int(row["user_id"]),
                "nickname": row["nickname"],
                "attempts": int(row["attempts"] or 0),
                "accuracy": round(int(row["correct"] or 0) / max(1, int(row["total"] or 0)) * 100),
                "correct": int(row["correct"] or 0),
                "total": int(row["total"] or 0),
            }
            for row in students
        ],
    }


def wrong_questions(user_id: int, limit: int = 30) -> dict:
    """从最近小测答案中提取错题（同行同题去重，保留最近一次），并给出优先复习点位。"""
    rows = fetch_all(
        "SELECT id, spot_id, spot_name, kind, answers_json, create_time FROM quiz_attempt "
        "WHERE user_id = %s ORDER BY id DESC LIMIT 80",
        (user_id,),
    )
    seen: set[tuple] = set()
    questions: list[dict] = []
    spot_counts: dict[int, dict] = {}
    for row in rows:
        try:
            answers = json.loads(row["answers_json"] or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(answers, list):
            continue
        for item in answers:
            if not isinstance(item, dict):
                continue
            q = str(item.get("q") or "").strip()
            picked = item.get("picked")
            answer = item.get("answer")
            if not q or isinstance(picked, bool) or isinstance(answer, bool):
                continue
            try:
                picked_int, answer_int = int(picked), int(answer)
            except (TypeError, ValueError):
                continue
            if picked_int == answer_int or answer_int < 0:
                continue
            spot_id = int(row["spot_id"]) if row["spot_id"] is not None else 0
            key = (spot_id, q)
            if key in seen:
                continue
            seen.add(key)
            options = item.get("options") if isinstance(item.get("options"), list) else []
            entry = {
                "spot_id": spot_id,
                "spot_name": row["spot_name"] or "综合练习",
                "question": q[:300],
                "options": [str(opt)[:160] for opt in options[:6]],
                "picked": picked_int,
                "answer": answer_int,
                "explain": str(item.get("explain") or "")[:300],
                "kind": row["kind"],
                "time": fmt_time(row["create_time"]),
            }
            questions.append(entry)
            if len(questions) >= limit:
                break
            stat = spot_counts.setdefault(
                int(row["spot_id"]) if row["spot_id"] is not None else 0,
                {"spot_id": int(row["spot_id"]) if row["spot_id"] is not None else 0,
                 "spot_name": row["spot_name"] or "综合练习", "wrong_count": 0},
            )
            stat["wrong_count"] += 1
        if len(questions) >= limit:
            break
    spots = sorted(spot_counts.values(), key=lambda item: (-item["wrong_count"], item["spot_name"]))
    return {
        "count": len(questions),
        "questions": questions,
        "spots": spots,
        "review_plan": [
            f"先复习「{item['spot_name']}」：还有 {item['wrong_count']} 道错题"
            for item in spots[:3]
        ],
    }
