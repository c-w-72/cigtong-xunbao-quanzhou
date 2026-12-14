"""管理端盖章（打卡）记录：列表与 CSV 导出。

分层位置：api 层；数据在 repositories.checkins，导出格式在 csv_export。
依赖方向：api → auth / repositories.checkins / csv_export / utils。
关键约束：
- 列表与导出共用同一套筛选条件，保证「看到什么就导出什么」；
- CSV 带 UTF-8 BOM，并对 = + - @ 开头的单元格前置单引号，防 Excel 公式注入；
- 导出不分页但有 5000 行上限，响应头 X-Row-Count 给前端提示条数。
"""

from __future__ import annotations

from datetime import date

from flask import Blueprint, request

from ..auth import admin_required
from ..csv_export import build_csv_response
from ..errors import BizError
from ..repositories import checkins as checkin_repo
from ..response import ok, page_data
from ..utils import page_args

admin_checkins_bp = Blueprint("admin_checkins", __name__)

CSV_HEADERS = [
    "记录ID",
    "用户ID",
    "昵称",
    "设备号(脱敏)",
    "景点ID",
    "景点名称",
    "距离(米)",
    "半径(米)",
    "纬度",
    "经度",
    "盖章时间",
]


def _filters() -> dict:
    """把查询串整理成仓储层认识的筛选项，并校验日期格式与 spot_id。"""
    spot_arg = request.args.get("spot_id", "").strip()
    spot_id: int | None = None
    if spot_arg != "":
        try:
            spot_id = int(spot_arg)
        except (TypeError, ValueError) as exc:
            raise BizError(
                400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
            ) from exc

    start_date = request.args.get("start", "").strip()
    end_date = request.args.get("end", "").strip()
    for field, value in (("start", start_date), ("end", end_date)):
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise BizError(
                    400, "参数错误", errors=[{"field": field, "message": "日期格式应为 YYYY-MM-DD"}]
                ) from exc

    return {
        "spot_id": spot_id,
        "keyword": request.args.get("keyword", "").strip(),
        "start_date": start_date,
        "end_date": end_date,
    }


@admin_checkins_bp.get("/admin/checkins")
@admin_required
def list_checkins():
    """GET /api/admin/checkins：盖章记录分页，附昵称与脱敏设备号。"""
    page, page_size = page_args()
    items, total = checkin_repo.list_admin(page, page_size, **_filters())
    return ok(page_data(items, page, page_size, total))


@admin_checkins_bp.get("/admin/checkins/export")
@admin_required
def export_checkins():
    """GET /api/admin/checkins/export：按当前筛选导出 CSV（UTF-8 BOM）。"""
    rows = checkin_repo.export_rows(**_filters())
    body = [
        [
            row["id"],
            row["user_id"],
            row["nickname"],
            row["device_id"],
            row["spot_id"],
            row["spot_name"],
            row["distance_m"],
            row["radius_m"],
            row["lat"],
            row["lng"],
            row["checkin_time"],
        ]
        for row in rows
    ]
    return build_csv_response(CSV_HEADERS, body, "checkins.csv")
