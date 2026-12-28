"""研学成果报告（AI 小组/个人）与只读公开分享页（v1.6）。

分层位置：api 层；统计复用 tasks._compose 与既有 repos，公开快照落 repositories.reports。
关键约束：
- 报告只依据真实统计事实；AI 未配置/失败/限流时回退规则模板，保证教师和学生可用；
- 公开分享页只含昵称、小组名、点位、进度与报告，不含设备号/用户 id/密钥；
- 分享链接是只读快照，重新分享会刷新快照但保留原 token（已发出的链接仍可打开）。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from html import escape as html_escape
from secrets import token_hex
from typing import Any

from flask import Blueprint, Response, request

from .. import ai
from ..auth import admin_required, current_admin, current_user, device_required
from ..errors import BizError
from ..repositories import checkins as checkin_repo
from ..repositories import favorites as fav_repo
from ..repositories import quiz_attempts as quiz_repo
from ..repositories import reports as report_repo
from ..repositories import spots as spot_repo
from ..repositories import study_tasks as task_repo
from ..response import ok
from ..utils import TIME_FORMAT, json_body, path_id
from .tasks import _compose

reports_bp = Blueprint("reports", __name__)


def _now_text() -> str:
    return datetime.now().strftime(TIME_FORMAT)


def _safe_int(value: Any, default: int = 0, maximum: int = 100000) -> int:
    if isinstance(value, bool):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(0, min(maximum, number))


def _quiz_facts(raw: Any) -> dict:
    quiz = raw if isinstance(raw, dict) else {}
    attempts = _safe_int(quiz.get("attempts"), 0, 9999)
    best_total = _safe_int(quiz.get("bestTotal", quiz.get("best_total")), 0, 20)
    best_correct = min(
        best_total, _safe_int(quiz.get("bestCorrect", quiz.get("best_correct")), 0, 20)
    )
    total_questions = _safe_int(quiz.get("totalQuestions", quiz.get("total_questions")), 0, 100000)
    if attempts == 0:
        best_correct = 0
        return {
            "attempts": 0,
            "best_correct": 0,
            "best_total": 0,
            "total_correct": 0,
            "total_questions": 0,
            "best_text": "尚未完成小测",
        }
    if total_questions == 0:
        total_questions = best_total * attempts
    total_correct = min(
        total_questions,
        _safe_int(quiz.get("totalCorrect", quiz.get("total_correct")), 0, 100000),
    )
    return {
        "attempts": attempts,
        "best_correct": best_correct,
        "best_total": best_total,
        "total_correct": total_correct,
        "total_questions": total_questions,
        "best_text": f"{best_correct}/{best_total}",
    }


def _group_facts(task: dict) -> dict:
    detail = _compose([task], include_members=True)[0]
    spot_details = []
    for spot in detail["spots"]:
        done_by = [str(item).split("（")[0] for item in spot.get("done_by", [])]
        spot_details.append(
            {
                "name": spot["name"],
                "district": spot.get("district") or "",
                "category": spot.get("category") or "",
                "done": bool(spot.get("done")),
                "qualified": bool(spot.get("qualified", spot.get("done"))),
                "required_members": int(spot.get("required_members") or 1),
                "stamped_count": int(spot.get("stamped_count") or 0),
                "done_by": done_by,
            }
        )
    user_ids = [member["user_id"] for member in detail.get("members", [])]
    quiz_counts = quiz_repo.counts_for_users(user_ids)
    member_details = []
    for member in detail.get("members", []):
        quiz_stat = quiz_counts.get(member["user_id"], {})
        member_details.append(
            {
                "nickname": member["nickname"],
                "completed_spots": member["completed_spots"],
                "total_spots": detail["total_spots"],
                "quiz_attempts": int(quiz_stat.get("attempts") or 0),
                "quiz_correct": int(quiz_stat.get("correct") or 0),
                "quiz_total": int(quiz_stat.get("total") or 0),
            }
        )
    observations = checkin_repo.notes_for_users(user_ids, detail["spot_ids"], limit=20)
    for item in observations:
        item.pop("user_id", None)
        item.pop("spot_id", None)
    status_label = "已结束" if detail["status"] != 1 else ("已截止" if detail["overdue"] else "进行中")
    facts = {
        "group_name": detail["group_name"],
        "task_title": detail["title"],
        "status_label": status_label,
        "deadline": detail.get("deadline") or "未设置",
        "progress_percent": detail["progress_percent"],
        "completed_spots": detail["completed_spots"],
        "total_spots": detail["total_spots"],
        "min_active_members": detail.get("min_active_members", 1),
        "pending_spots": [spot["name"] for spot in spot_details if not spot["qualified"]],
        "completed_spot_names": [spot["name"] for spot in spot_details if spot["qualified"]],
        "members_count": detail["members_count"],
        "active_members": detail["active_members"],
        "recent_checkin_time": detail.get("recent_checkin_time") or "暂无",
        "inactive_members": [
            member["nickname"] for member in member_details if member["completed_spots"] == 0
        ],
        "spot_details": spot_details,
        "member_details": member_details,
        "observations": observations,
        "observation_count": len(observations),
        "quiz_attempts": sum(m["quiz_attempts"] for m in member_details),
        "quiz_correct": sum(m["quiz_correct"] for m in member_details),
        "quiz_total": sum(m["quiz_total"] for m in member_details),
    }
    return facts


def _personal_facts(user_id: int, quiz_raw: Any) -> dict:
    user = current_user()
    checkins, total_records = checkin_repo.list_mine(user_id, 1, 1000)
    published, _ = spot_repo.list_published(1, 100)
    spot_by_id = {int(spot["id"]): spot for spot in published}
    stamped: dict[int, dict] = {}
    for item in checkins:
        spot_id = int(item["spot_id"])
        if spot_id in stamped:
            stamped[spot_id]["checkin_count"] += 1
            stamped[spot_id]["last_time"] = max(stamped[spot_id]["last_time"], item["checkin_time"])
            continue
        spot = spot_by_id.get(spot_id, {})
        stamped[spot_id] = {
            "spot_id": spot_id,
            "name": item.get("spot_name") or spot.get("name") or f"点位 {spot_id}",
            "district": item.get("district") or spot.get("district") or "",
            "category": spot.get("category") or "",
            "last_time": item["checkin_time"],
            "checkin_count": 1,
        }
    stamped_spots = sorted(stamped.values(), key=lambda row: row["last_time"], reverse=True)
    favorites = fav_repo.list_by_user(user_id)
    task_rows = task_repo.list_for_user(user_id)
    joined_tasks = _compose(task_rows, viewer_id=user_id)
    task_details = [
        {
            "title": task["title"],
            "group_name": task["group_name"],
            "progress_percent": task["progress_percent"],
            "my_done_count": task.get("my_done_count", 0),
            "total_spots": task["total_spots"],
            "status_label": (
                "已结束" if task["status"] != 1 else ("已截止" if task["overdue"] else "进行中")
            ),
        }
        for task in joined_tasks
    ]
    server_quiz = quiz_repo.stats_for_user(user_id)
    quiz = server_quiz if server_quiz.get("attempts") else _quiz_facts(quiz_raw)
    notes = [
        {
            "spot_name": item.get("spot_name") or "",
            "note": item.get("note") or "",
            "has_photo": bool(item.get("photo")),
            "checkin_time": item.get("checkin_time") or "",
        }
        for item in checkins
        if item.get("note")
    ]
    facts = {
        "nickname": user["nickname"],
        "stamp_count": len(stamped_spots),
        "checkin_records": total_records,
        "stamped_spots": [
            {
                "name": item["name"],
                "district": item["district"],
                "category": item["category"],
                "last_time": item["last_time"],
                "checkin_count": item["checkin_count"],
            }
            for item in stamped_spots[:40]
        ],
        "favorite_count": len(favorites),
        "favorite_spots": [item["name"] for item in favorites[:12]],
        "joined_tasks": len(joined_tasks),
        "completed_tasks": sum(1 for task in joined_tasks if task["progress_percent"] >= 100),
        "task_details": task_details[:12],
        "quiz": quiz,
        "notes_count": len(notes),
        "recent_notes": notes[:10],
    }
    return facts


def _template_report(kind: str, facts: dict) -> dict:
    if kind == "group":
        group_name = facts["group_name"]
        completed = facts["completed_spots"]
        total = facts["total_spots"]
        active = facts["active_members"]
        members = facts["members_count"]
        task_title = facts["task_title"]
        title = f"{group_name} · 研学小组报告"
        done_text = "、".join(facts["completed_spot_names"]) or "暂无"
        if completed == 0:
            summary = (
                f"{group_name}正在开展「{task_title}」研学，共规划 {total} 个站点，目前还没有点位被点亮。"
                f"小组已有 {members} 位成员，{facts['status_label']}。先选最近的一站出发，第一位同学的盖章就会让小组亮起第一颗星。"
            )
        elif completed == total:
            summary = (
                f"{group_name}已完成「{task_title}」全部 {total} 个站点，当前参与成员 {active} 位，"
                f"最近打卡时间 {facts['recent_checkin_time']}。小组已把整条路线走通，可以把研学成果沉淀为报告、证书与下一步小测。"
            )
        else:
            summary = (
                f"{group_name}正在开展「{task_title}」研学，已点亮 {completed}/{total} 站（{facts['progress_percent']}%），"
                f"已点亮：{done_text}。{members} 位成员中有 {active} 位参与打卡，当前状态{facts['status_label']}。"
            )
        highlights = [
            f"已完成 {completed}/{total} 站，进度 {facts['progress_percent']}%",
            f"已点亮：{done_text}",
            f"参与成员 {active}/{members} 位，最近打卡：{facts['recent_checkin_time']}",
        ]
        if facts["member_details"]:
            personal_best = "、".join(
                f"{member['nickname']} {member['completed_spots']}/{member['total_spots']} 站"
                for member in facts["member_details"][:6]
            )
            highlights.append(f"成员贡献：{personal_best}")
        suggestions = []
        if facts["pending_spots"]:
            suggestions.append(f"下一段优先补上：{'、'.join(facts['pending_spots'][:4])}")
        else:
            suggestions.append("路线已全部点亮，建议完成研学小测并生成通关证书")
        if facts["inactive_members"]:
            suggestions.append(f"提醒尚未打卡的成员：{'、'.join(facts['inactive_members'][:6])}")
        if facts["status_label"] == "已截止" or facts["status_label"] == "已结束":
            suggestions.append("任务已截止/结束，可结合实际参与情况整理总结或复制为新任务")
        elif facts["deadline"] != "未设置":
            suggestions.append(f"注意截止时间 {facts['deadline']}，提前为未完成站点留出时间")
        return {"title": title, "summary": summary, "highlights": highlights, "suggestions": suggestions}

    nickname = facts["nickname"]
    quiz = facts["quiz"]
    spot_names = "、".join(item["name"] for item in facts["stamped_spots"][:5]) or "还没有盖章点位"
    title = f"{nickname}的泉州研学成长报告"
    if facts["stamp_count"] == 0:
        summary = (
            f"{nickname}已经开启泉州世遗研学之旅：目前尚未留下盖章足迹，已收藏 {facts['favorite_count']} 个点位、"
            f"加入 {facts['joined_tasks']} 个小组任务。{quiz['best_text']}。先从最感兴趣的一站出发，完成第一次盖章就能点亮成长档案。"
        )
    else:
        summary = (
            f"{nickname}已在 {facts['stamp_count']} 个点位留下研学足迹（共 {facts['checkin_records']} 次有效打卡），"
            f"已收藏 {facts['favorite_count']} 个点位，参与 {facts['joined_tasks']} 个小组任务，"
            f"小测表现：{quiz['best_text']}。已点亮：{spot_names}。把现场观察和讲解词连起来，就是一份属于自己的泉州研学档案。"
        )
    highlights = [
        f"盖章足迹：{facts['stamp_count']} 个点位 / {facts['checkin_records']} 次打卡",
        f"已点亮：{spot_names}",
        f"收藏 {facts['favorite_count']} 个点位，加入 {facts['joined_tasks']} 个小组任务",
        f"研学小测：{quiz['best_text']}（已挑战 {quiz['attempts']} 轮）",
    ]
    suggestions = []
    if facts["stamp_count"] == 0:
        suggestions.append("先完成第一个点位的到站打卡，或把喜欢的点位加入收藏")
    elif facts["stamp_count"] < 4:
        suggestions.append("继续探索不同区县与类别的点位，让足迹更丰富")
    else:
        suggestions.append("可以回看已打卡点位讲解词，尝试生成研学通关证书")
    if quiz["attempts"] == 0:
        suggestions.append("到点位页完成一轮研学小测，检验一下现场观察成果")
    elif quiz["best_correct"] < quiz["best_total"]:
        suggestions.append("再挑战一次研学小测，争取刷新最佳成绩")
    if facts["joined_tasks"] == 0:
        suggestions.append("向老师或组长获取邀请码，加入小组任务一起点亮路线")
    else:
        suggestions.append("进入小组任务看看下一站，并把学情同步给同伴")
    return {"title": title, "summary": summary, "highlights": highlights, "suggestions": suggestions}


def _coerce_report(raw: Any, kind: str) -> dict | None:
    """校验前端传回的预览报告（仅用于分享时避免重复调用 AI）。"""
    if not isinstance(raw, dict):
        return None
    title = str(raw.get("title") or "").strip()
    summary = str(raw.get("summary") or "").strip()
    highlights = raw.get("highlights")
    suggestions = raw.get("suggestions")
    if not title or not summary:
        return None
    if not isinstance(highlights, list) or not isinstance(suggestions, list):
        return None
    highlights = [str(item).strip() for item in highlights if str(item or "").strip()][:4]
    suggestions = [str(item).strip() for item in suggestions if str(item or "").strip()][:4]
    if len(highlights) < 2 or len(suggestions) < 2:
        return None
    generated_by = raw.get("generated_by") if raw.get("generated_by") in ("ai", "template") else "ai"
    return {
        "title": title[:80],
        "summary": summary[:600],
        "highlights": [item[:90] for item in highlights],
        "suggestions": [item[:100] for item in suggestions],
        "generated_by": generated_by,
        "provider": str(raw.get("provider") or "")[:80],
        "model": str(raw.get("model") or "")[:80],
        "notice": str(raw.get("notice") or "")[:160],
        "generated_at": str(raw.get("generated_at") or _now_text())[:32],
        "kind": kind,
    }


def _build_report(kind: str, facts: dict, limiter_key: str) -> dict:
    notice = ""
    report: dict | None = None
    if not ai.configured():
        notice = "AI 服务未配置，已使用规则模板生成"
    else:
        try:
            ai.check_rate_limit(limiter_key)
            report = ai.generate_report(kind, facts)
            report.update(
                generated_by="ai",
                provider=ai.PROVIDER_NAME,
                model=ai.model_name(),
                notice="",
            )
        except BizError as exc:
            notice = (
                "AI 使用较频繁，已使用规则模板生成"
                if exc.code == 429
                else "AI 生成暂不可用，已使用规则模板生成"
            )
        except Exception:  # noqa: BLE001 - 上游/解析失败一律回退模板，报告功能始终可用
            notice = "AI 生成暂不可用，已使用规则模板生成"
    if report is None:
        report = _template_report(kind, facts)
        report.update(generated_by="template", provider="rule-based", model="rule-based")
    report.update(
        kind=kind,
        facts=facts,
        notice=notice,
        generated_at=_now_text(),
    )
    return report


def _public_spots(facts: dict) -> list[dict]:
    return [
        {
            "name": spot["name"],
            "district": spot["district"],
            "category": spot["category"],
            "done": spot["done"],
            "done_by": spot["done_by"],
        }
        for spot in facts["spot_details"]
    ]


def _snapshot_payload(scope: str, report: dict, facts: dict, extra: dict | None = None) -> dict:
    payload: dict[str, Any] = {
        "version": 1,
        "scope": scope,
        "report": report,
        "generated_at": report["generated_at"],
    }
    if scope == "group":
        payload["facts"] = facts
        payload["spots"] = _public_spots(facts)
    else:
        payload["facts"] = facts
    if extra:
        payload.update(extra)
    return payload


def _parse_expires_days(raw: Any) -> int:
    """分享有效天数：默认 30 天；0 表示永久；非法值 400。"""
    if raw in (None, ""):
        return 30
    if isinstance(raw, bool):
        raise BizError(400, "参数错误", errors=[{"field": "expires_days", "message": "必须是 0—365 的整数"}])
    try:
        days = int(raw)
    except (TypeError, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "expires_days", "message": "必须是 0—365 的整数"}]
        ) from exc
    if days != 0 and not 1 <= days <= 365:
        raise BizError(
            400, "参数错误", errors=[{"field": "expires_days", "message": "只能在 0（永久）或 1—365 天"}]
        )
    return days


def _expires_at_text(days: int) -> str | None:
    if days == 0:
        return None
    return (datetime.now() + timedelta(days=days)).strftime(TIME_FORMAT)


def _share_meta(share: dict, *, refreshed: bool | None = None) -> dict:
    meta = {
        "token": share["token"],
        "url": request.host_url.rstrip("/") + "/api/share/" + share["token"],
        "expires_at": share.get("expires_at"),
        "revoked": bool(share.get("revoked")),
        "expired": bool(share.get("expired")),
        "view_count": int(share.get("view_count") or 0),
        "last_view_time": share.get("last_view_time") or None,
        "update_time": share.get("update_time") or "",
    }
    if refreshed is not None:
        meta["refreshed"] = refreshed
    return meta


def _save_share(
    *,
    scope: str,
    owner_id: int,
    title: str,
    group_name: str,
    created_by: str,
    report: dict,
    facts: dict,
    expires_days: int = 30,
    extra: dict | None = None,
) -> dict:
    payload = _snapshot_payload(scope, report, facts, extra)
    expires_at = _expires_at_text(expires_days)
    existing = report_repo.get_by_owner(scope, owner_id)
    if existing and not existing.get("revoked"):
        report_repo.update_snapshot(
            existing["id"],
            title=title,
            group_name=group_name,
            created_by=created_by,
            payload=payload,
            expires_at=expires_at,
        )
        saved = report_repo.get_by_owner(scope, owner_id)
        return _share_meta(saved, refreshed=True)
    if existing and existing.get("revoked"):
        token = token_hex(16)
        report_repo.update_snapshot(
            existing["id"],
            title=title,
            group_name=group_name,
            created_by=created_by,
            payload=payload,
            expires_at=expires_at,
            token=token,
            reset_views=True,
        )
        saved = report_repo.get_by_owner(scope, owner_id)
        return _share_meta(saved, refreshed=False)
    token = token_hex(16)
    report_repo.create_snapshot(
        token=token,
        scope=scope,
        owner_id=owner_id,
        title=title,
        group_name=group_name,
        created_by=created_by,
        payload=payload,
        expires_at=expires_at,
    )
    saved = report_repo.get_by_owner(scope, owner_id)
    return _share_meta(saved, refreshed=False)


@reports_bp.post("/admin/tasks/<task_id>/report")
@admin_required
def admin_task_report(task_id: str):
    """POST /api/admin/tasks/{id}/report：生成小组 AI 研学报告（失败自动回退规则模板）。"""
    task_id_int = path_id(task_id)
    task = task_repo.get_by_id(task_id_int)
    if not task:
        raise BizError(404, "任务不存在")
    admin = current_admin()
    facts = _group_facts(task)
    report = _build_report("group", facts, f"admin-report:{admin['id']}")
    return ok(report)


@reports_bp.post("/admin/tasks/<task_id>/share")
@admin_required
def admin_task_share(task_id: str):
    """POST /api/admin/tasks/{id}/share：保存小组报告快照并生成只读公开链接。"""
    task_id_int = path_id(task_id)
    task = task_repo.get_by_id(task_id_int)
    if not task:
        raise BizError(404, "任务不存在")
    data = json_body()
    expires_days = _parse_expires_days(data.get("expires_days"))
    admin = current_admin()
    facts = _group_facts(task)
    report = _coerce_report(data.get("report"), "group")
    if report is None:
        report = _build_report("group", facts, f"admin-report:{admin['id']}")
    report["facts"] = facts
    report["generated_at"] = _now_text()
    evaluation = task_repo.get_evaluation(task_id_int)
    created_by = str(admin.get("name") or admin.get("username") or "")
    shared = _save_share(
        scope="group",
        owner_id=task_id_int,
        title=report["title"] or f"{task['group_name']}研学报告",
        group_name=task["group_name"],
        created_by=created_by,
        report=report,
        facts=facts,
        expires_days=expires_days,
        extra={"evaluation": evaluation},
    )
    return ok(
        {
            **shared,
            "report": report,
            "generated_at": report["generated_at"],
            "evaluation": evaluation,
        }
    )


@reports_bp.get("/admin/tasks/<task_id>/share")
@admin_required
def admin_task_share_info(task_id: str):
    """GET /api/admin/tasks/{id}/share：当前分享链接状态（有效期/撤回/访问次数）。"""
    task_id_int = path_id(task_id)
    if not task_repo.get_by_id(task_id_int):
        raise BizError(404, "任务不存在")
    share = report_repo.get_by_owner("group", task_id_int)
    if not share:
        return ok({"exists": False, "view_count": 0})
    return ok({"exists": True, **_share_meta(share)})


@reports_bp.post("/admin/tasks/<task_id>/share/revoke")
@admin_required
def admin_task_share_revoke(task_id: str):
    """POST /api/admin/tasks/{id}/share/revoke：立即撤回公开链接，旧 token 永久失效。"""
    task_id_int = path_id(task_id)
    if not task_repo.get_by_id(task_id_int):
        raise BizError(404, "任务不存在")
    share = report_repo.get_by_owner("group", task_id_int)
    if not share:
        raise BizError(404, "尚未生成分享链接")
    report_repo.revoke(share["id"])
    refreshed = report_repo.get_by_owner("group", task_id_int)
    return ok({"exists": True, **_share_meta(refreshed)})


@reports_bp.post("/admin/tasks/<task_id>/report/feedback")
@admin_required
def admin_task_report_feedback(task_id: str):
    """POST /api/admin/tasks/{id}/report/feedback：记录教师对 AI 报告“有用/需改进”的反馈。"""
    task_id_int = path_id(task_id)
    if not task_repo.get_by_id(task_id_int):
        raise BizError(404, "任务不存在")
    data = json_body()
    if not isinstance(data.get("helpful"), bool):
        raise BizError(400, "参数错误", errors=[{"field": "helpful", "message": "必须是 true/false"}])
    reason = str(data.get("reason") or "").strip()
    if len(reason) > 300:
        raise BizError(400, "参数错误", errors=[{"field": "reason", "message": "不能超过 300 个字符"}])
    admin = current_admin()
    created_by = str(admin.get("name") or admin.get("username") or "")
    report_repo.add_feedback(
        scope="group",
        owner_id=task_id_int,
        helpful=bool(data["helpful"]),
        reason=reason,
        created_by=created_by,
    )
    return ok(
        {
            "recorded": True,
            "summary": report_repo.feedback_summary("group", task_id_int),
        }
    )


@reports_bp.post("/reports/personal")
@device_required(write=True)
def personal_report():
    """POST /api/reports/personal：生成当前设备的个人研学成长报告（可带本地小测摘要）。"""
    user = current_user()
    data = json_body()
    facts = _personal_facts(user["id"], data.get("quiz"))
    report = _build_report("personal", facts, f"personal-report:{user['id']}")
    return ok(report)


@reports_bp.post("/reports/personal/share")
@device_required(write=True)
def personal_report_share():
    """POST /api/reports/personal/share：保存个人报告快照并生成只读公开链接。"""
    user = current_user()
    data = json_body()
    expires_days = _parse_expires_days(data.get("expires_days"))
    facts = _personal_facts(user["id"], data.get("quiz"))
    report = _coerce_report(data.get("report"), "personal")
    if report is None:
        report = _build_report("personal", facts, f"personal-report:{user['id']}")
    report["facts"] = facts
    report["generated_at"] = _now_text()
    shared = _save_share(
        scope="personal",
        owner_id=user["id"],
        title=report["title"] or f"{user['nickname']}的研学成长报告",
        group_name="",
        created_by=user["nickname"],
        report=report,
        facts=facts,
        expires_days=expires_days,
    )
    return ok({**shared, "report": report, "generated_at": report["generated_at"]})


@reports_bp.get("/reports/personal/share")
@device_required()
def personal_report_share_info():
    """GET /api/reports/personal/share：个人报告分享状态。"""
    user = current_user()
    share = report_repo.get_by_owner("personal", user["id"])
    if not share:
        return ok({"exists": False, "view_count": 0})
    return ok({"exists": True, **_share_meta(share)})


@reports_bp.post("/reports/personal/share/revoke")
@device_required(write=True)
def personal_report_share_revoke():
    """POST /api/reports/personal/share/revoke：撤回个人分享链接。"""
    user = current_user()
    share = report_repo.get_by_owner("personal", user["id"])
    if not share:
        raise BizError(404, "尚未生成分享链接")
    report_repo.revoke(share["id"])
    refreshed = report_repo.get_by_owner("personal", user["id"])
    return ok({"exists": True, **_share_meta(refreshed)})


@reports_bp.post("/reports/personal/feedback")
@device_required(write=True)
def personal_report_feedback():
    """POST /api/reports/personal/feedback：记录学生对个人 AI 报告的反馈。"""
    user = current_user()
    data = json_body()
    if not isinstance(data.get("helpful"), bool):
        raise BizError(400, "参数错误", errors=[{"field": "helpful", "message": "必须是 true/false"}])
    reason = str(data.get("reason") or "").strip()
    if len(reason) > 300:
        raise BizError(400, "参数错误", errors=[{"field": "reason", "message": "不能超过 300 个字符"}])
    report_repo.add_feedback(
        scope="personal",
        owner_id=user["id"],
        helpful=bool(data["helpful"]),
        reason=reason,
        created_by=user["nickname"],
    )
    return ok(
        {"recorded": True, "summary": report_repo.feedback_summary("personal", user["id"])}
    )


def _render_share_page(share: dict) -> str:
    payload = share["payload"]
    report = payload.get("report") if isinstance(payload.get("report"), dict) else {}
    facts = payload.get("facts") if isinstance(payload.get("facts"), dict) else {}
    scope = share["scope"]
    is_group = scope == "group"
    title = html_escape(str(report.get("title") or share["title"]))
    summary = html_escape(str(report.get("summary") or ""))
    generated_at = html_escape(str(payload.get("generated_at") or share["update_time"]))
    kind_label = "小组研学报告" if is_group else "个人研学成长报告"
    subtitle = (
        html_escape(f"{share['group_name']} · {facts.get('task_title', '')}")
        if is_group
        else html_escape(f"{facts.get('nickname', share['created_by'])} 的泉州世遗研学档案")
    )
    if is_group:
        stats = [
            ("完成站点", f"{facts.get('completed_spots', 0)}/{facts.get('total_spots', 0)}"),
            ("小组进度", f"{facts.get('progress_percent', 0)}%"),
            ("参与成员", f"{facts.get('active_members', 0)}/{facts.get('members_count', 0)}"),
            ("当前状态", str(facts.get("status_label") or "—")),
        ]
    else:
        quiz = facts.get("quiz") if isinstance(facts.get("quiz"), dict) else {}
        stats = [
            ("盖章点位", f"{facts.get('stamp_count', 0)} 个"),
            ("有效打卡", f"{facts.get('checkin_records', 0)} 次"),
            ("收藏点位", f"{facts.get('favorite_count', 0)} 个"),
            ("小测最佳", str(quiz.get("best_text") or "尚未完成")),
        ]
    stats_html = "".join(
        f'<div class="stat"><span>{html_escape(label)}</span><strong>{html_escape(value)}</strong></div>'
        for label, value in stats
    )
    highlights = report.get("highlights") if isinstance(report.get("highlights"), list) else []
    suggestions = report.get("suggestions") if isinstance(report.get("suggestions"), list) else []
    highlights_html = "".join(f"<li>{html_escape(str(item))}</li>" for item in highlights)
    suggestions_html = "".join(f"<li>{html_escape(str(item))}</li>" for item in suggestions)
    detail_html = ""
    if is_group:
        spots = facts.get("spot_details") if isinstance(facts.get("spot_details"), list) else []
        spot_html = "".join(
            '<div class="spot {cls}"><b>{name}</b><small>{meta}</small>{who}</div>'.format(
                cls="done" if spot.get("done") else "pending",
                name=html_escape(str(spot.get("name") or "")),
                meta=html_escape(
                    f"{spot.get('district', '')} · {spot.get('category', '')}".strip(" ·")
                ),
                who=(
                    "<em>✅ " + html_escape("、".join(spot.get("done_by") or [])) + "</em>"
                    if spot.get("done")
                    else "<em>未点亮</em>"
                ),
            )
            for spot in spots
            if isinstance(spot, dict)
        )
        members = (
            facts.get("member_details") if isinstance(facts.get("member_details"), list) else []
        )
        member_html = "".join(
            '<span class="chip">{name} · {done}/{total} 站</span>'.format(
                name=html_escape(str(member.get("nickname") or "")),
                done=html_escape(str(member.get("completed_spots", 0))),
                total=html_escape(str(member.get("total_spots", 0))),
            )
            for member in members
            if isinstance(member, dict)
        )
        evaluation = payload.get("evaluation") if isinstance(payload.get("evaluation"), dict) else {}
        rubric = evaluation.get("rubric") if isinstance(evaluation.get("rubric"), dict) else {}
        rubric_names = [
            ("participation", "参与度"),
            ("completion", "完成度"),
            ("inquiry", "探究深度"),
            ("collaboration", "协作"),
        ]
        rubric_html = "".join(
            f'<span class="chip"><b>{label}</b> {int(rubric.get(key) or 0)}/5</span>'
            for key, label in rubric_names
            if isinstance(rubric.get(key), int) or str(rubric.get(key) or "").isdigit()
        )
        evaluation_html = ""
        if rubric_html or str(evaluation.get("teacher_comment") or "").strip():
            evaluation_html = (
                '<section class="card"><h2>教师评价量规</h2>'
                f'<div class="chips">{rubric_html}</div>'
                f'<p class="summary" style="margin-top:10px">{html_escape(str(evaluation.get("teacher_comment") or "老师暂未填写评语"))}</p>'
                f'<p class="muted" style="font-size:12px">评价人：{html_escape(str(evaluation.get("updated_by") or "教师"))} · {html_escape(str(evaluation.get("update_time") or ""))}</p></section>'
            )
        observations = (
            facts.get("observations") if isinstance(facts.get("observations"), list) else []
        )
        note_html = "".join(
            '<div class="note"><b>{name}</b><small>{spot} · {time}</small><p>{note}</p></div>'.format(
                name=html_escape(str(item.get("nickname") or "")),
                spot=html_escape(str(item.get("spot_name") or "")),
                time=html_escape(str(item.get("checkin_time") or "")[5:16]),
                note=html_escape(str(item.get("note") or "")),
            )
            for item in observations[:10]
            if isinstance(item, dict)
        )
        observation_html = (
            f'<section class="card"><h2>行中观察笔记</h2>{note_html}</section>'
            if note_html
            else ""
        )
        detail_html = (
            f'{evaluation_html}'
            f'{observation_html}'
            f'<section class="card"><h2>研学路线 · 逐站点亮</h2><div class="spots">{spot_html}</div></section>'
            f'<section class="card"><h2>成员参与</h2><div class="chips">{member_html or "<span class=chip>暂无成员</span>"}</div></section>'
        )
    else:
        stamped = (
            facts.get("stamped_spots")
            if isinstance(facts.get("stamped_spots"), list)
            else []
        )
        stamp_html = "".join(
            '<span class="chip done">{name} · {district}</span>'.format(
                name=html_escape(str(item.get("name") or "")),
                district=html_escape(str(item.get("district") or "")),
            )
            for item in stamped[:20]
            if isinstance(item, dict)
        )
        tasks = (
            facts.get("task_details")
            if isinstance(facts.get("task_details"), list)
            else []
        )
        task_html = "".join(
            '<div class="task"><span>{title}</span><b>{group} · 小组 {progress}%</b></div>'.format(
                title=html_escape(str(task.get("title") or "")),
                group=html_escape(str(task.get("group_name") or "")),
                progress=html_escape(str(task.get("progress_percent", 0))),
            )
            for task in tasks
            if isinstance(task, dict)
        )
        detail_html = (
            f'<section class="card"><h2>我的盖章足迹</h2><div class="chips">{stamp_html or "<span class=chip>还没有盖章点位</span>"}</div></section>'
            f'<section class="card"><h2>我参与的小组任务</h2>{task_html or "<p class=muted>暂未加入小组任务</p>"}</section>'
        )
    notice = str(report.get("notice") or "")
    notice_html = f'<p class="notice">{html_escape(notice)}</p>' if notice else ""
    expires_text = html_escape(share.get("expires_at") or "长期有效（可由分享人随时撤回）")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{title} · 刺桐寻宝泉州世遗研学</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:linear-gradient(160deg,#f8efe1,#e6efe7 55%,#dfeaf0);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;color:#2b1d16;line-height:1.7}}
.wrap{{max-width:860px;margin:0 auto;padding:28px 16px 44px}}
.hero{{background:linear-gradient(135deg,#8f2d1f,#b64a2f 55%,#c99552);color:#fff;border-radius:22px;padding:28px 24px;box-shadow:0 16px 38px rgba(106,44,25,.25)}}
.tag{{display:inline-block;font-size:12px;letter-spacing:1px;padding:4px 10px;border-radius:999px;background:rgba(255,255,255,.2)}}
h1{{margin:12px 0 6px;font-size:26px;line-height:1.35}} .sub{{margin:0;opacity:.9;font-size:14px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:16px 0 0}}
.stat{{background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.25);border-radius:14px;padding:12px}}
.stat span{{display:block;font-size:12px;opacity:.82}} .stat strong{{display:block;font-size:21px;margin-top:2px}}
.card{{background:#fffdf8;border:1px solid #eadfcd;border-radius:18px;padding:20px 20px 18px;margin-top:16px;box-shadow:0 8px 24px rgba(78,49,25,.06)}}
h2{{margin:0 0 10px;font-size:18px;color:#8a3720}} .summary{{margin:0;font-size:15.5px;white-space:pre-wrap}}
.notice{{margin:10px 0 0;font-size:12px;color:#9b6b3d}} .muted{{color:#927f71;font-size:14px}}
ul,ol{{margin:0;padding-left:22px}} li{{margin:6px 0}}
.spots{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}}
.spot{{border:1px solid #e8dcc9;border-radius:14px;padding:11px 13px;background:#faf4ea}} .spot.done{{background:#eef8ef;border-color:#b9dfbf}}
.spot b{{display:block;font-size:15px}} .spot small{{display:block;color:#8a7667;font-size:12px}} .spot em{{display:block;font-style:normal;font-size:12px;margin-top:4px;color:#3f7a48}}
.spot.pending em{{color:#9b8a7c}} .chips{{display:flex;flex-wrap:wrap;gap:8px}}
.chip{{display:inline-block;border:1px solid #e7d8c3;background:#fff7e9;border-radius:999px;padding:6px 11px;font-size:13px}} .chip.done{{background:#eef8ef;border-color:#b9dfbf}}
.task{{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;border-bottom:1px dashed #eadfcd;padding:8px 0;font-size:14px}} .task:last-child{{border-bottom:0}} .task b{{color:#8a3720;font-weight:600}}
.foot{{text-align:center;color:#8f7b6b;font-size:12px;margin-top:22px;line-height:1.8}}
.toolbar{{text-align:right;margin-top:10px}} .print-btn{{border:1px solid #eadfcd;background:#fffdf8;color:#8a3720;border-radius:999px;padding:7px 14px;font-size:13px;cursor:pointer}}
.note{{border-bottom:1px dashed #eadfcd;padding:8px 0}} .note:last-child{{border-bottom:0}} .note b{{color:#0b3c5d}} .note small{{display:block;color:#927f71;font-size:12px}} .note p{{margin:4px 0 0}}
@media(max-width:520px){{.hero{{padding:22px 18px;border-radius:18px}} h1{{font-size:22px}} .card{{padding:16px 15px;border-radius:16px}} .wrap{{padding:16px 12px 32px}}}}
@media print{{body{{background:#fff}}.card,.hero{{box-shadow:none}}.print-btn{{display:none}}.card{{break-inside:avoid}}}}
</style></head>
<body><main class="wrap">
<header class="hero"><span class="tag">刺桐寻宝 · 泉州世遗研学 · {kind_label}</span>
<h1>{title}</h1><p class="sub">{subtitle}</p>
<div class="stats">{stats_html}</div></header>
<div class="toolbar"><button class="print-btn" onclick="window.print()">🖨 打印 / 导出 PDF</button></div>
<section class="card"><h2>成长寄语</h2><p class="summary">{summary}</p>{notice_html}</section>
<section class="card"><h2>本次亮点</h2><ul>{highlights_html}</ul></section>
<section class="card"><h2>下一步建议</h2><ol>{suggestions_html}</ol></section>
{detail_html}
<p class="foot">生成时间：{generated_at} · 有效期至：{expires_text}<br>本页为只读分享快照，仅包含昵称、点位与学习统计，不展示设备号等隐私信息。<br>刺桐寻宝 · 泉州世遗研学</p>
</main></body></html>"""


@reports_bp.get("/share/<token>")
def public_share(token: str):
    """GET /api/share/{token}：无需登录的只读 HTML 研学成果页。"""
    raw = str(token or "").strip().lower()
    if len(raw) != 32 or any(ch not in "0123456789abcdef" for ch in raw):
        return Response(
            "<!doctype html><html lang='zh-CN'><meta charset='utf-8'><body style='font-family:sans-serif;padding:40px;text-align:center'><h2>分享链接无效</h2><p>请向分享人确认链接是否完整。</p></body></html>",
            status=404,
            mimetype="text/html",
        )
    share = report_repo.get_by_token(raw)
    if not share:
        return Response(
            "<!doctype html><html lang='zh-CN'><meta charset='utf-8'><body style='font-family:sans-serif;padding:40px;text-align:center'><h2>分享内容不存在或已失效</h2><p>请向分享人确认链接。</p></body></html>",
            status=404,
            mimetype="text/html",
        )
    if share.get("revoked") or share.get("expired"):
        message = "该分享链接已被分享人撤回。" if share.get("revoked") else "该分享链接已超过有效期。"
        return Response(
            "<!doctype html><html lang='zh-CN'><meta charset='utf-8'><body style='font-family:sans-serif;padding:40px;text-align:center'><h2>分享链接已失效</h2><p>"
            + html_escape(message)
            + "</p></body></html>",
            status=410,
            mimetype="text/html",
        )
    if report_repo.increment_view(share["id"]) == 0:
        return Response(
            "<!doctype html><html lang='zh-CN'><meta charset='utf-8'><body style='font-family:sans-serif;padding:40px;text-align:center'><h2>分享链接已失效</h2><p>该分享链接已被撤回或已过期。</p></body></html>",
            status=410,
            mimetype="text/html",
        )
    response = Response(_render_share_page(share), mimetype="text/html")
    response.headers["Cache-Control"] = "no-store"
    return response
