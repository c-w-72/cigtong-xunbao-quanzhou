"""教师工作台（看板）聚合接口。

分层位置：api 层；数据在 repositories.dashboard。
依赖方向：api → auth / repositories / response。
关键约束：
- 只有管理员可访问（401 拦截）；
- 返回结构稳定：{counts, trend, top_spots, recent_checkins, recent_ai_logs}；
- 不新增表、不改迁移，完全由现有 7 张表聚合。
"""

from __future__ import annotations

from flask import Blueprint

from ..auth import admin_required
from ..repositories import dashboard as dashboard_repo
from ..response import ok

admin_dashboard_bp = Blueprint("admin_dashboard", __name__)


@admin_dashboard_bp.get("/admin/dashboard/summary")
@admin_required
def dashboard_summary():
    """GET /api/admin/dashboard/summary：教师端首页一次取齐 5 组聚合数据。"""
    return ok(dashboard_repo.summary())
