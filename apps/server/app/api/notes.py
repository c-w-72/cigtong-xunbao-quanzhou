"""观察笔记作品墙与教师点评接口（v1.8）。"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required, current_admin, current_user, device_required
from ..errors import BizError
from ..repositories import notes as note_repo
from ..response import ok, page_data
from ..utils import json_body, page_args, path_id

notes_bp = Blueprint("notes", __name__)


def _note_or_404(note_id: int) -> dict:
    note = note_repo.get_note(note_id)
    if not note:
        raise BizError(404, "观察笔记不存在或已被清理")
    return note


def _comment_payload(data: dict) -> str:
    content = str(data.get("content") or "").strip()
    if not content:
        raise BizError(400, "参数错误", errors=[{"field": "content", "message": "点评内容不能为空"}])
    if len(content) > 300:
        raise BizError(400, "参数错误", errors=[{"field": "content", "message": "点评不能超过 300 个字"}])
    return content


@notes_bp.get("/notes/wall")
@device_required()
def notes_wall():
    """GET /api/notes/wall：观察笔记作品墙（优秀优先），含点赞与评论。"""
    page, page_size = page_args(20)
    items, total = note_repo.wall(page, page_size, viewer_id=current_user()["id"])
    return ok(page_data(items, page, page_size, total))


@notes_bp.post("/notes/<note_id>/like")
@device_required(write=True)
def like_note(note_id: str):
    note_id_int = path_id(note_id)
    _note_or_404(note_id_int)
    user = current_user()
    note_repo.add_like(note_id_int, user["id"], user["nickname"])
    return ok({"note_id": note_id_int, "liked": True, "like_count": note_repo.like_count(note_id_int)})


@notes_bp.delete("/notes/<note_id>/like")
@device_required(write=True)
def unlike_note(note_id: str):
    note_id_int = path_id(note_id)
    _note_or_404(note_id_int)
    note_repo.remove_like(note_id_int, current_user()["id"])
    return ok({"note_id": note_id_int, "liked": False, "like_count": note_repo.like_count(note_id_int)})


@notes_bp.post("/notes/<note_id>/comments")
@device_required(write=True)
def comment_note(note_id: str):
    note_id_int = path_id(note_id)
    _note_or_404(note_id_int)
    content = _comment_payload(json_body())
    user = current_user()
    comment = note_repo.add_comment(
        note_id_int,
        author_type="student",
        author_id=user["id"],
        author_name=user["nickname"],
        content=content,
    )
    return ok(comment)


@notes_bp.get("/admin/notes")
@admin_required
def admin_notes():
    """GET /api/admin/notes：教师查看全部观察笔记，支持设为优秀与教师点评。"""
    page, page_size = page_args(20)
    keyword = (request.args.get("keyword") or "").strip()
    items, total = note_repo.admin_list(page, page_size, keyword=keyword)
    return ok(page_data(items, page, page_size, total))


@notes_bp.post("/admin/notes/<note_id>/feature")
@admin_required
def admin_feature_note(note_id: str):
    note_id_int = path_id(note_id)
    _note_or_404(note_id_int)
    data = json_body()
    if not isinstance(data.get("featured"), bool):
        raise BizError(400, "参数错误", errors=[{"field": "featured", "message": "必须是 true/false"}])
    admin = current_admin()
    admin_name = str(admin.get("name") or admin.get("username") or "")
    note_repo.set_featured(note_id_int, bool(data["featured"]), admin_name)
    return ok({"note_id": note_id_int, "featured": bool(data["featured"])})


@notes_bp.post("/admin/notes/<note_id>/comments")
@admin_required
def admin_comment_note(note_id: str):
    note_id_int = path_id(note_id)
    _note_or_404(note_id_int)
    content = _comment_payload(json_body())
    admin = current_admin()
    admin_name = str(admin.get("name") or admin.get("username") or "")
    comment = note_repo.add_comment(
        note_id_int,
        author_type="teacher",
        author_id=int(admin["id"]),
        author_name=f"教师 · {admin_name}",
        content=content,
    )
    return ok(comment)
