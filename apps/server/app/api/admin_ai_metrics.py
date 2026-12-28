"""教师端 AI 可观测性接口（v1.7）：近 N 天调用数、成功率、耗时、Token 估算。"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..repositories import ai_metrics
from ..response import ok

admin_ai_metrics_bp = Blueprint("admin_ai_metrics", __name__)


@admin_ai_metrics_bp.get("/admin/ai-metrics")
@admin_required
def get_ai_metrics():
    raw_days = (request.args.get("days") or "7").strip()
    try:
        days = int(raw_days)
    except ValueError:
        days = 7
    return ok(ai_metrics.summary(days))
