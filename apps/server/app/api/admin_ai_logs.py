"""管理端 AI 问答记录：列表、详情、标差评。

分层位置：api 层；数据在 repositories.chat_logs。
依赖方向：api → auth / repositories / utils / response。
关键约束：
- 列表过滤：spot_id / is_bad(0|1) / keyword，非法值 400；
- 详情含完整 answer 与 error_msg（已脱敏），教师据此判断回答质量；
- 标差评幂等：重复标 true 结果一致，返回 {id, is_bad}。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import chat_logs
from ..response import ok, page_data
from ..utils import json_body, page_args, path_id

admin_ai_logs_bp = Blueprint("admin_ai_logs", __name__)


def _spot_filter() -> int | None:
    """spot_id 过滤参数；空表示不过滤。"""
    raw = request.args.get("spot_id", "").strip()
    if raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
        ) from exc


@admin_ai_logs_bp.get("/admin/ai-logs")
@admin_required
def list_logs():
    """GET /api/admin/ai-logs：问答记录分页，时间倒序。"""
    page, page_size = page_args()

    is_bad: int | None = None
    bad_arg = request.args.get("is_bad", "").strip()
    if bad_arg != "":
        if bad_arg not in {"0", "1"}:
            raise BizError(400, "参数错误", errors=[{"field": "is_bad", "message": "只能是 0 或 1"}])
        is_bad = int(bad_arg)

    items, total = chat_logs.list_admin(
        page,
        page_size,
        spot_id=_spot_filter(),
        is_bad=is_bad,
        keyword=request.args.get("keyword", "").strip(),
    )
    return ok(page_data(items, page, page_size, total))


@admin_ai_logs_bp.get("/admin/ai-logs/<log_id>")
@admin_required
def get_log(log_id: str):
    """GET /api/admin/ai-logs/{id}：单条详情（含完整答案与 error_msg）。"""
    detail = chat_logs.get_detail(path_id(log_id))
    if not detail:
        raise BizError(404, "问答记录不存在")
    return ok(detail)


@admin_ai_logs_bp.patch("/admin/ai-logs/<log_id>/bad")
@admin_required
def patch_bad(log_id: str):
    """PATCH /api/admin/ai-logs/{id}/bad：标/取消差评，返回 {id, is_bad}。"""
    number = path_id(log_id)
    if not chat_logs.exists(number):
        raise BizError(404, "问答记录不存在")

    data = json_body()
    raw = data.get("is_bad")
    if isinstance(raw, bool):
        is_bad = 1 if raw else 0
    else:
        try:
            is_bad = int(raw)
        except (TypeError, ValueError) as exc:
            raise BizError(
                400, "参数错误", errors=[{"field": "is_bad", "message": "必须是 true/false 或 0/1"}]
            ) from exc
        if is_bad not in {0, 1}:
            raise BizError(
                400, "参数错误", errors=[{"field": "is_bad", "message": "必须是 true/false 或 0/1"}]
            )

    chat_logs.set_bad(number, is_bad)
    return ok({"id": number, "is_bad": is_bad})
