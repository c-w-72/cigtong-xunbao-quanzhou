"""研学小组任务：教师发布任务 / 学情看板，学生凭邀请码加入、逐站打卡进度。

分层位置：api 层；SQL 在 repositories.study_tasks，点位信息在 repositories.spots。
依赖方向：api → auth / repositories / response / utils。
关键约束：
- 学情全部由 study_task_member 与 checkin 实时派生，不新增进度冗余表，也不改 core 表；
- 管理端接口全部 @admin_required；学生加入/我的任务 @device_required(write=True/默认)；
- 创建校验：标题/小组名必填且限长，spot_ids 为非空整数数组且都真实存在，截止时间格式合法；
- 邀请码 6 位随机大写字母数字（去掉 I/O/0/1 易混字符），数据库 UNIQUE 兜底。
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from secrets import choice
from urllib.parse import quote

from flask import Blueprint, Response, request
from pymysql.err import IntegrityError

from ..auth import admin_required, current_admin, current_user, device_required
from ..errors import BizError
from ..repositories import checkins as checkin_repo
from ..repositories import notes as note_repo
from ..repositories import quiz_attempts as quiz_repo
from ..repositories import spots as spot_repo
from ..repositories import study_tasks as task_repo
from ..repositories import task_templates as template_repo
from ..response import ok, page_data
from ..utils import TIME_FORMAT, json_body, page_args, path_id

study_tasks_bp = Blueprint("study_tasks", __name__)

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6


def _field_error(field: str, message: str) -> BizError:
    return BizError(400, "参数错误", errors=[{"field": field, "message": message}])


def _parse_deadline(raw) -> str | None:
    """截止时间：接受 YYYY-MM-DD 或 YYYY-MM-DD HH:MM[:SS]；空/None 表示不设截止。"""
    if raw in (None, ""):
        return None
    if not isinstance(raw, str):
        raise _field_error("deadline", "必须是时间字符串")
    text = raw.strip().replace("T", " ")
    if not text:
        return None
    for fmt in (TIME_FORMAT, "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, fmt)
            if fmt == "%Y-%m-%d":
                parsed = parsed.replace(hour=23, minute=59, second=59)
            return parsed.strftime(TIME_FORMAT)
        except ValueError:
            continue
    raise _field_error("deadline", "格式应为 YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS")


def _parse_spot_ids(raw) -> list[int]:
    """点位 id 数组：非空、去重、元素为正整数（最多 30 个，足够一条多站路线）。"""
    if not isinstance(raw, list) or not raw:
        raise _field_error("spot_ids", "至少选择 1 个点位")
    ids: list[int] = []
    for item in raw:
        if isinstance(item, bool):
            raise _field_error("spot_ids", "点位 id 必须是正整数")
        try:
            value = int(item)
        except (TypeError, ValueError) as exc:
            raise _field_error("spot_ids", "点位 id 必须是正整数") from exc
        if value <= 0 or value in ids:
            raise _field_error("spot_ids", "点位 id 必须是正整数且不能重复")
        ids.append(value)
    if len(ids) > 30:
        raise _field_error("spot_ids", "一条任务最多 30 个点位")
    missing = []
    for spot_id in ids:
        if not spot_repo.get_any(spot_id):
            missing.append(spot_id)
    if missing:
        raise _field_error("spot_ids", f"点位不存在：{missing}")
    return ids


def _new_join_code() -> str:
    """生成未占用的 6 位邀请码（最多尝试 40 次，碰撞概率极低）。"""
    for _ in range(40):
        code = "".join(choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not task_repo.code_exists(code):
            return code
    raise RuntimeError("无法生成唯一邀请码")


def _compose(
    tasks: list[dict], *, viewer_id: int | None = None, include_members: bool = False
) -> list[dict]:
    """给任务补上学情派生字段：每个点位是否已被小组成员打卡、总体进度、成员明细。"""
    if not tasks:
        return []
    task_ids = [task["id"] for task in tasks]
    members = task_repo.members_for_tasks(task_ids)
    members_by_task: dict[int, list[dict]] = {tid: [] for tid in task_ids}
    for member in members:
        members_by_task.setdefault(member["task_id"], []).append(member)

    user_ids = sorted({member["user_id"] for member in members})
    all_spot_ids = list(dict.fromkeys(spot_id for task in tasks for spot_id in task["spot_ids"]))
    pairs = (
        task_repo.checkin_pairs(user_ids, spot_ids=all_spot_ids)
        if user_ids and all_spot_ids
        else []
    )
    pairs_by_user_spot: dict[tuple[int, int], str] = {
        (pair["user_id"], pair["spot_id"]): pair["last_time"] or "" for pair in pairs
    }
    week_cutoff = (datetime.now() - timedelta(days=7)).strftime(TIME_FORMAT)

    # 一次取齐当前页所有任务涉及的点位，避免每个点位一次 SELECT 的 N+1；
    # 缺失的 id 用下方占位对象兜底（如点位已被删除而任务快照仍保留）。
    spots_by_id = spot_repo.get_many(all_spot_ids)

    def spot_info(spot_id: int) -> dict:
        spot = spots_by_id.get(int(spot_id))
        if not spot:
            return {
                "id": spot_id,
                "name": "点位已删除",
                "district": "",
                "category": "",
                "lat": None,
                "lng": None,
                "image": "",
            }
        return {
            "id": spot["id"],
            "name": spot["name"],
            "district": spot["district"],
            "category": spot["category"],
            "lat": spot["lat"],
            "lng": spot["lng"],
            "image": spot["image"],
            "status": int(spot.get("status", 1)),
        }

    result: list[dict] = []
    for task in tasks:
        task_members = members_by_task.get(task["id"], [])
        member_ids = {member["user_id"] for member in task_members}
        member_name = {member["user_id"]: member["nickname"] for member in task_members}
        spot_ids = task["spot_ids"]
        done_by: dict[int, list[dict]] = {sid: [] for sid in spot_ids}
        recent_time = ""
        for user_id in member_ids:
            for spot_id in spot_ids:
                last_time = pairs_by_user_spot.get((user_id, spot_id))
                if last_time is None:
                    continue
                done_by[spot_id].append(
                    {"user_id": user_id, "nickname": member_name.get(user_id, ""), "time": last_time}
                )
                if last_time > recent_time:
                    recent_time = last_time
        spots_payload = []
        required_members = max(1, int(task.get("min_active_members") or 1))
        for spot_id in spot_ids:
            info = spot_info(spot_id)
            done_list = done_by.get(spot_id, [])
            distinct_done = {d["user_id"] for d in done_list}
            item = {
                **info,
                "done": bool(done_list),
                "qualified": bool(done_list) and len(distinct_done) >= required_members,
                "required_members": required_members,
                "stamped_count": len(distinct_done),
                "done_by": [f"{d['nickname']}（{d['time'][5:16]}）" for d in done_list],
            }
            if viewer_id is not None:
                item["my_done"] = any(d["user_id"] == viewer_id for d in done_list)
            spots_payload.append(item)

        total_spots = len(spot_ids)
        completed_spots = sum(1 for item in spots_payload if item["qualified"])
        active_members = sum(
            1 for member in task_members if any(
                (member["user_id"], spot_id) in pairs_by_user_spot for spot_id in spot_ids
            )
        )
        summary = {
            **task,
            "spots": spots_payload,
            "members_count": len(task_members),
            "active_members": active_members,
            "completed_spots": completed_spots,
            "total_spots": total_spots,
            "progress_percent": round(completed_spots / total_spots * 100) if total_spots else 0,
            "recent_checkin_time": recent_time or None,
            "recent_week_checkins": sum(
                1
                for user_id in member_ids
                for spot_id in spot_ids
                if (pairs_by_user_spot.get((user_id, spot_id)) or "") >= week_cutoff
            ),
        }
        if viewer_id is not None:
            my_done = [sid for sid in spot_ids if (viewer_id, sid) in pairs_by_user_spot]
            summary["my_done_spot_ids"] = my_done
            summary["my_done_count"] = len(my_done)
        if include_members:
            members_payload = []
            for member in task_members:
                done_ids = [
                    spot_id
                    for spot_id in spot_ids
                    if (member["user_id"], spot_id) in pairs_by_user_spot
                ]
                times = [
                    pairs_by_user_spot[(member["user_id"], spot_id)]
                    for spot_id in done_ids
                    if pairs_by_user_spot[(member["user_id"], spot_id)]
                ]
                members_payload.append(
                    {
                        "user_id": member["user_id"],
                        "nickname": member["nickname"],
                        "device_id": member["device_id"],
                        "user_status": member["user_status"],
                        "join_time": member["join_time"],
                        "completed_spots": len(done_ids),
                        "done_spot_ids": done_ids,
                        "undone_spot_ids": [
                            spot_id for spot_id in spot_ids if spot_id not in done_ids
                        ],
                        "last_checkin_time": max(times) if times else None,
                    }
                )
            summary["members"] = members_payload
        result.append(summary)
    return result


@study_tasks_bp.get("/admin/tasks")
@admin_required
def admin_list_tasks():
    """GET /api/admin/tasks?page=&page_size=&status=&keyword=：任务列表 + 学情进度。"""
    page, page_size = page_args(20)
    status_raw = (request.args.get("status") or "").strip()
    status: int | None = None
    if status_raw != "":
        if status_raw not in ("0", "1"):
            raise _field_error("status", "只能是 0 或 1")
        status = int(status_raw)
    keyword = (request.args.get("keyword") or "").strip()
    term = (request.args.get("term") or "").strip()
    tasks, total = task_repo.list_admin(page, page_size, status=status, keyword=keyword, term=term)
    return ok(page_data(_compose(tasks), page, page_size, total))


def _validate_task_payload(data: dict) -> tuple[str, str, list[int], str | None, int, str, str]:
    """创建与编辑共用的参数校验；错误字段一次收齐为 BizError(400, errors=…)。"""
    title = str(data.get("title") or "").strip()
    group_name = str(data.get("group_name") or "").strip()
    errors: list[dict] = []
    if not title:
        errors.append({"field": "title", "message": "不能为空"})
    elif len(title) > 100:
        errors.append({"field": "title", "message": "不能超过 100 个字符"})
    if not group_name:
        errors.append({"field": "group_name", "message": "不能为空"})
    elif len(group_name) > 50:
        errors.append({"field": "group_name", "message": "不能超过 50 个字符"})
    spot_ids: list[int] | None = None
    try:
        spot_ids = _parse_spot_ids(data.get("spot_ids"))
    except BizError as exc:
        errors.extend(exc.errors or [{"field": "spot_ids", "message": exc.message}])
    deadline: str | None = None
    try:
        deadline = _parse_deadline(data.get("deadline"))
    except BizError as exc:
        errors.extend(exc.errors or [{"field": "deadline", "message": exc.message}])
    raw_min_members = data.get("min_active_members", 1)
    min_active_members = 1
    if raw_min_members not in (None, ""):
        if isinstance(raw_min_members, bool):
            errors.append({"field": "min_active_members", "message": "必须是 1—9 的整数"})
        else:
            try:
                min_active_members = int(raw_min_members)
            except (TypeError, ValueError):
                errors.append({"field": "min_active_members", "message": "必须是 1—9 的整数"})
            else:
                if not 1 <= min_active_members <= 9:
                    errors.append({"field": "min_active_members", "message": "只能在 1—9 人之间"})
    if errors:
        raise BizError(400, "参数错误", errors=errors)
    assert spot_ids is not None
    class_name = str(data.get("class_name") or "").strip()
    term = str(data.get("term") or "").strip()
    if len(class_name) > 50:
        raise _field_error("class_name", "不能超过 50 个字符")
    if len(term) > 32:
        raise _field_error("term", "不能超过 32 个字符")
    return title, group_name, spot_ids, deadline, min_active_members, class_name, term


def _admin_task_detail_payload(task_id: int) -> dict:
    """管理员任务详情：学情 + 评价量规/评语 + 应到名单核对（缺报名单由昵称实时匹配）。"""
    task = task_repo.get_by_id(task_id)
    item = _compose([task], include_members=True)[0]
    item["evaluation"] = task_repo.get_evaluation(task_id)
    names = task_repo.list_roster(task_id)
    member_names = {member["nickname"] for member in item.get("members", [])}
    item["roster"] = {
        "names": names,
        "joined": [name for name in names if name in member_names],
        "missing": [name for name in names if name not in member_names],
    }
    return item


@study_tasks_bp.post("/admin/tasks")
@admin_required
def admin_create_task():
    """POST /api/admin/tasks：发布小组研学任务，返回任务详情（含邀请码）。"""
    title, group_name, spot_ids, deadline, min_active_members, class_name, term = _validate_task_payload(json_body())
    admin = current_admin()
    created_by = str(admin.get("name") or admin.get("username") or "")
    # _new_join_code 先探测未占用，但探测与 INSERT 之间仍可能有并发撞码；
    # 由数据库 uk_join_code 唯一键兜底，捕获重复键后换新邀请码重试（最多 5 次）。
    task_id: int | None = None
    for _ in range(5):
        join_code = _new_join_code()
        try:
            task_id = task_repo.create(
                title=title,
                group_name=group_name,
                spot_ids=spot_ids,
                join_code=join_code,
                deadline=deadline,
                created_by=created_by,
                min_active_members=min_active_members,
                class_name=class_name,
                term=term,
            )
            break
        except IntegrityError:
            continue
    if task_id is None:
        raise BizError(503, "邀请码生成繁忙，请稍后重试")
    return ok(_admin_task_detail_payload(task_id))


@study_tasks_bp.put("/admin/tasks/<task_id>")
@admin_required
def admin_update_task(task_id: str):
    """PUT /api/admin/tasks/{id}：编辑标题/小组/路线/截止时间（延期）；不改邀请码与成员。"""
    task_id_int = path_id(task_id)
    if not task_repo.get_by_id(task_id_int):
        raise BizError(404, "任务不存在")
    title, group_name, spot_ids, deadline, min_active_members, class_name, term = _validate_task_payload(json_body())
    task_repo.update_fields(
        task_id_int,
        title=title,
        group_name=group_name,
        spot_ids=spot_ids,
        deadline=deadline,
        min_active_members=min_active_members,
        class_name=class_name,
        term=term,
    )
    return ok(_admin_task_detail_payload(task_id_int))


@study_tasks_bp.put("/admin/tasks/<task_id>/evaluation")
@admin_required
def admin_save_evaluation(task_id: str):
    """PUT /api/admin/tasks/{id}/evaluation：保存教师四维量规评分与评语。"""
    task_id_int = path_id(task_id)
    if not task_repo.get_by_id(task_id_int):
        raise BizError(404, "任务不存在")
    data = json_body()
    comment = str(data.get("teacher_comment") or "").strip()
    errors: list[dict] = []
    if len(comment) > 1000:
        errors.append({"field": "teacher_comment", "message": "评语不能超过 1000 个字符"})
    raw_rubric = data.get("rubric") if isinstance(data.get("rubric"), dict) else {}
    rubric: dict[str, int] = {}
    for key in ("participation", "completion", "inquiry", "collaboration"):
        raw_value = raw_rubric.get(key, 0)
        if isinstance(raw_value, bool):
            errors.append({"field": f"rubric.{key}", "message": "必须是 0—5 的整数"})
            continue
        try:
            value = int(raw_value)
        except (TypeError, ValueError):
            errors.append({"field": f"rubric.{key}", "message": "必须是 0—5 的整数"})
            continue
        if not 0 <= value <= 5:
            errors.append({"field": f"rubric.{key}", "message": "必须是 0—5 的整数"})
            continue
        rubric[key] = value
    if errors:
        raise BizError(400, "参数错误", errors=errors)
    admin = current_admin()
    updated_by = str(admin.get("name") or admin.get("username") or "")
    evaluation = task_repo.save_evaluation(
        task_id_int, teacher_comment=comment, rubric=rubric, updated_by=updated_by
    )
    return ok(evaluation)


@study_tasks_bp.put("/admin/tasks/<task_id>/roster")
@admin_required
def admin_save_roster(task_id: str):
    """PUT /api/admin/tasks/{id}/roster：整表替换应到名单（names 数组或逗号/换行文本）。"""
    task_id_int = path_id(task_id)
    if not task_repo.get_by_id(task_id_int):
        raise BizError(404, "任务不存在")
    data = json_body()
    raw_names = data.get("names")
    if raw_names is None:
        text = str(data.get("text") or "")
        raw_names = [
            piece.strip()
            for line in text.replace("，", ",").replace("、", ",").splitlines()
            for piece in line.split(",")
        ]
    if not isinstance(raw_names, list):
        raise _field_error("names", "必须是名单数组")
    names: list[str] = []
    for item in raw_names:
        name = str(item or "").strip()
        if not name:
            continue
        if len(name) > 30:
            raise _field_error("names", "每个姓名不能超过 30 个字符")
        if name not in names:
            names.append(name)
    if len(names) > 100:
        raise _field_error("names", "名单最多 100 人")
    task_repo.replace_roster(task_id_int, names)
    return ok(_admin_task_detail_payload(task_id_int)["roster"])


@study_tasks_bp.get("/admin/task-templates")
@admin_required
def admin_list_task_templates():
    """GET /api/admin/task-templates：服务端保存的教师任务模板（跨设备）。"""
    return ok({"list": template_repo.list_all(50)})


@study_tasks_bp.post("/admin/task-templates")
@admin_required
def admin_create_task_template():
    """POST /api/admin/task-templates：保存当前任务表单为可复用模板（不保存邀请码）。"""
    data = json_body()
    name = str(data.get("name") or "").strip()
    errors: list[dict] = []
    if not name:
        errors.append({"field": "name", "message": "不能为空"})
    elif len(name) > 30:
        errors.append({"field": "name", "message": "不能超过 30 个字符"})
    title = str(data.get("title") or "").strip()[:100]
    group_name = str(data.get("group_name") or "").strip()[:50]
    template = str(data.get("template") or "custom").strip()[:20] or "custom"
    spot_ids: list[int] = []
    try:
        spot_ids = _parse_spot_ids(data.get("spot_ids"))
    except BizError as exc:
        errors.extend(exc.errors or [{"field": "spot_ids", "message": exc.message}])
    deadline = str(data.get("deadline") or "").strip()[:32]
    if deadline:
        try:
            deadline = _parse_deadline(deadline) or ""
        except BizError as exc:
            errors.extend(exc.errors or [{"field": "deadline", "message": exc.message}])
    if errors:
        raise BizError(400, "参数错误", errors=errors)
    admin = current_admin()
    created_by = str(admin.get("name") or admin.get("username") or "")
    template_id = template_repo.create(
        name=name,
        title=title,
        group_name=group_name,
        template=template,
        spot_ids=spot_ids,
        deadline=deadline,
        created_by=created_by,
    )
    return ok(template_repo.get(template_id))


@study_tasks_bp.delete("/admin/task-templates/<template_id>")
@admin_required
def admin_delete_task_template(template_id: str):
    template_id_int = path_id(template_id)
    if not template_repo.get(template_id_int):
        raise BizError(404, "模板不存在")
    template_repo.delete(template_id_int)
    return ok({"id": template_id_int})


@study_tasks_bp.get("/admin/tasks/analytics")
@admin_required
def admin_task_analytics():
    """GET /api/admin/tasks/analytics：班级概览、小组排行榜与各站点完成率（取最近 100 条）。"""
    tasks, total = task_repo.list_admin(1, 100)
    items = _compose(tasks)
    active = [item for item in items if item["status"] == 1 and not item["overdue"]]
    overdue = [item for item in items if item["status"] == 1 and item["overdue"]]
    finished = [item for item in items if item["status"] == 0]
    overview = {
        "total_tasks": total,
        "active_tasks": len(active),
        "overdue_tasks": len(overdue),
        "finished_tasks": len(finished),
        "total_members": sum(item["members_count"] for item in items),
        "active_members": sum(item["active_members"] for item in items),
        "completed_spots": sum(item["completed_spots"] for item in items),
        "total_spots": sum(item["total_spots"] for item in items),
        "avg_progress": (
            round(sum(item["progress_percent"] for item in items) / len(items)) if items else 0
        ),
        "avg_participation": (
            round(
                sum(item["active_members"] for item in items)
                / max(1, sum(item["members_count"] for item in items))
                * 100
            )
            if items
            else 0
        ),
    }
    ranked = sorted(
        items,
        key=lambda item: (
            -item["progress_percent"],
            -item["completed_spots"],
            -item["active_members"],
            -item["members_count"],
            item["id"],
        ),
    )
    def _board(ordered: list[dict]) -> list[dict]:
        return [
            {
                "rank": index,
                "id": item["id"],
                "title": item["title"],
                "group_name": item["group_name"],
                "progress_percent": item["progress_percent"],
                "completed_spots": item["completed_spots"],
                "total_spots": item["total_spots"],
                "members_count": item["members_count"],
                "active_members": item["active_members"],
                "participation_rate": round(
                    item["active_members"] / item["members_count"] * 100
                )
                if item["members_count"]
                else 0,
                "recent_week_checkins": item.get("recent_week_checkins", 0),
                "min_active_members": item.get("min_active_members", 1),
                "status": item["status"],
                "overdue": item["overdue"],
                "recent_checkin_time": item["recent_checkin_time"],
            }
            for index, item in enumerate(ordered[:20], start=1)
        ]

    leaderboard = _board(ranked)
    participation_board = _board(
        sorted(
            items,
            key=lambda item: (
                -round(item["active_members"] / max(1, item["members_count"]) * 100),
                -item["active_members"],
                -item["progress_percent"],
                item["id"],
            ),
        )
    )
    growth_board = _board(
        sorted(
            items,
            key=lambda item: (
                -item.get("recent_week_checkins", 0),
                -item["progress_percent"],
                -item["active_members"],
                item["id"],
            ),
        )
    )
    spots: dict[int, dict] = {}
    for item in items:
        for spot in item["spots"]:
            entry = spots.setdefault(
                spot["id"],
                {
                    "spot_id": spot["id"],
                    "name": spot["name"],
                    "district": spot.get("district", ""),
                    "category": spot.get("category", ""),
                    "assigned_tasks": 0,
                    "completed_tasks": 0,
                    "completion_rate": 0,
                },
            )
            entry["assigned_tasks"] += 1
            if spot.get("qualified", spot["done"]):
                entry["completed_tasks"] += 1
    spot_stats = []
    for entry in spots.values():
        entry["completion_rate"] = round(entry["completed_tasks"] / entry["assigned_tasks"] * 100)
        spot_stats.append(entry)
    spot_stats.sort(key=lambda entry: (entry["completion_rate"], entry["name"]))
    return ok(
        {
            "overview": overview,
            "leaderboard": leaderboard,
            "participation_board": participation_board,
            "growth_board": growth_board,
            "spot_stats": spot_stats,
            "terms": sorted({item.get("term") for item in items if item.get("term")}),
        }
    )


@study_tasks_bp.post("/admin/tasks/archive")
@admin_required
def admin_archive_term():
    """POST /api/admin/tasks/archive：按学期归档（结束该学期所有进行中的任务，不删数据）。"""
    data = json_body()
    term = str(data.get("term") or "").strip()
    if not term:
        raise _field_error("term", "请填写要归档的学期名称")
    affected = task_repo.archive_term(term)
    return ok({"term": term, "archived": affected})


@study_tasks_bp.get("/admin/tasks/<task_id>/export")
@admin_required
def admin_export_task_grades(task_id: str):
    """GET /api/admin/tasks/{id}/export：导出小组成绩表 CSV（Excel 可直接打开）。"""
    task_id_int = path_id(task_id)
    detail = _admin_task_detail_payload(task_id_int)
    user_ids = [member["user_id"] for member in detail.get("members", [])]
    quiz_counts = quiz_repo.counts_for_users(user_ids)
    spot_names = {spot["id"]: spot["name"] for spot in detail["spots"]}
    evaluation = detail.get("evaluation") or {}
    rubric = evaluation.get("rubric") or {}
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "小组",
            "任务标题",
            "学期",
            "班级",
            "成员昵称",
            "加入时间",
            "已完成达标站点数",
            "总站点数",
            "已完成达标站点",
            "未达标站点",
            "最近打卡时间",
            "小测轮数",
            "小测答对题数",
            "小测总题数",
            "小测正确率(%)",
            "教师评语",
            "参与度量规",
            "完成度量规",
            "探究深度量规",
            "协作量规",
        ]
    )
    for member in detail.get("members", []):
        done = [spot_names.get(sid, str(sid)) for sid in member.get("done_spot_ids", [])]
        undone = [spot_names.get(sid, str(sid)) for sid in member.get("undone_spot_ids", [])]
        q = quiz_counts.get(member["user_id"], {})
        q_total = int(q.get("total") or 0)
        accuracy = round(int(q.get("correct") or 0) / q_total * 100) if q_total else 0
        writer.writerow(
            [
                detail["group_name"],
                detail["title"],
                detail.get("term") or "",
                detail.get("class_name") or "",
                member["nickname"],
                member.get("join_time") or "",
                member.get("completed_spots", 0),
                detail["total_spots"],
                "、".join(done),
                "、".join(undone),
                member.get("last_checkin_time") or "",
                int(q.get("attempts") or 0),
                int(q.get("correct") or 0),
                q_total,
                accuracy,
                evaluation.get("teacher_comment") or "",
                rubric.get("participation", 0),
                rubric.get("completion", 0),
                rubric.get("inquiry", 0),
                rubric.get("collaboration", 0),
            ]
        )
    csv_text = "\ufeff" + output.getvalue()
    filename = quote(f"{detail['group_name']}_{detail['title']}_成绩表.csv")
    return Response(
        csv_text,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


@study_tasks_bp.get("/admin/weekly-report")
@admin_required
def admin_weekly_report():
    """GET /api/admin/weekly-report：近 7 天班级周报数据（打卡/小测/排行榜/卡点/作品）。"""
    tasks, _total = task_repo.list_admin(1, 100)
    items = _compose(tasks)
    ranked = sorted(
        items,
        key=lambda item: (
            -item["progress_percent"],
            -item["active_members"],
            -item["members_count"],
            item["id"],
        ),
    )
    weekly = checkin_repo.weekly_summary()
    quiz = quiz_repo.admin_summary(5)
    spots: list[dict] = []
    for item in items:
        for spot in item["spots"]:
            spots.append(
                {
                    "name": spot["name"],
                    "done": bool(spot.get("qualified", spot.get("done"))),
                    "task": item["group_name"],
                }
            )
    card_count = sum(1 for spot in spots if not spot["done"])
    summary = (
        f"近 7 天新增打卡 {weekly['checkins']} 次，参与学生 {weekly['students']} 人，"
        f"覆盖 {weekly['spots']} 个点位；云端小测累计 {quiz['overview']['attempts']} 轮，"
        f"平均正确率 {quiz['overview']['accuracy']}%；"
        f"当前仍有 {card_count} 个小组站点未达标，"
        f"优秀观察笔记 {note_repo.featured_count()} 篇。"
    )
    return ok(
        {
            "generated_at": datetime.now().strftime(TIME_FORMAT),
            "period": "近 7 天",
            "weekly": weekly,
            "quiz": quiz["overview"],
            "featured_notes": note_repo.featured_count(),
            "top_groups": [
                {
                    "group_name": item["group_name"],
                    "title": item["title"],
                    "progress_percent": item["progress_percent"],
                    "active_members": item["active_members"],
                    "members_count": item["members_count"],
                }
                for item in ranked[:3]
            ],
            "spot_alerts": [spot["name"] for spot in spots if not spot["done"]][:6],
            "quiz_by_spot": quiz["by_spot"][:5],
            "summary": summary,
        }
    )


@study_tasks_bp.get("/admin/tasks/<task_id>")
@admin_required
def admin_task_detail(task_id: str):
    """GET /api/admin/tasks/{id}：任务详情 + 成员进度 + 每个点位完成人。"""
    task_id_int = path_id(task_id)
    task = task_repo.get_by_id(task_id_int)
    if not task:
        raise BizError(404, "任务不存在")
    return ok(_admin_task_detail_payload(task_id_int))


@study_tasks_bp.patch("/admin/tasks/<task_id>/status")
@admin_required
def admin_set_task_status(task_id: str):
    """PATCH /api/admin/tasks/{id}/status：结束/恢复任务（body {status: 0|1}）。"""
    task_id_int = path_id(task_id)
    task = task_repo.get_by_id(task_id_int)
    if not task:
        raise BizError(404, "任务不存在")
    data = json_body()
    raw_status = data.get("status")
    if raw_status not in (0, 1) or isinstance(raw_status, bool):
        raise _field_error("status", "只能是 0 或 1")
    task_repo.set_status(task_id_int, int(raw_status))
    return ok(_admin_task_detail_payload(task_id_int))


@study_tasks_bp.delete("/admin/tasks/<task_id>")
@admin_required
def admin_delete_task(task_id: str):
    """DELETE /api/admin/tasks/{id}：删除任务，成员关联随之级联删除（不删盖章记录）。"""
    task_id_int = path_id(task_id)
    if not task_repo.get_by_id(task_id_int):
        raise BizError(404, "任务不存在")
    task_repo.delete_task(task_id_int)
    return ok({"id": task_id_int})


@study_tasks_bp.post("/tasks/join")
@device_required(write=True)
def join_task():
    """POST /api/tasks/join：学生输入 6 位邀请码加入小组任务（重复加入幂等）。"""
    data = json_body()
    code = str(data.get("code") or "").strip().upper()
    if len(code) != CODE_LENGTH:
        raise _field_error("code", "请输入 6 位小组邀请码")
    task = task_repo.get_by_code(code)
    if not task:
        raise BizError(404, "任务不存在，请检查邀请码")
    if task["status"] != 1:
        raise BizError(400, "该小组任务已结束，暂时不能加入")
    if task["overdue"]:
        raise BizError(400, "该小组任务已截止，暂时不能加入")
    user_id = current_user()["id"]
    task_repo.add_member(task["id"], user_id)
    refreshed = task_repo.get_by_id(task["id"])
    return ok(_compose([refreshed], viewer_id=user_id)[0])


@study_tasks_bp.get("/tasks/mine")
@device_required()
def my_tasks():
    """GET /api/tasks/mine：当前设备已加入的小组任务 + 逐站打卡进度。"""
    user_id = current_user()["id"]
    tasks = task_repo.list_for_user(user_id)
    items = _compose(tasks, viewer_id=user_id)
    return ok(page_data(items, 1, 50, len(items)))
