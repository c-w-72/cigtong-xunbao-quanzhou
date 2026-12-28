"""教师端审计日志接口（v1.8）。"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..repositories import admin_audit
from ..response import ok, page_data
from ..utils import page_args

admin_audit_bp = Blueprint("admin_audit", __name__)


@admin_audit_bp.get("/admin/audit-logs")
@admin_required
def list_audit_logs():
    """GET /api/admin/audit-logs?page=&page_size=&keyword=：管理员写操作审计（自动记录）。"""
    page, page_size = page_args(20)
    keyword = (request.args.get("keyword") or "").strip()
    items, total = admin_audit.list_logs(page, page_size, keyword=keyword)
    return ok(page_data(items, page, page_size, total))
