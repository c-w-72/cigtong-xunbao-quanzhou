"""接口层的小工具：JSON 请求体、时间格式、必填字段。

分层位置：api 与 repositories 共用，不包含具体业务规则。
依赖方向：utils 只依赖 errors，不导入 api / repositories。
关键约束：
- 时间统一输出 'YYYY-MM-DD HH:mm:ss'，与数据库字段和接口约定保持一致；
- 参数校验失败抛 BizError(400)，errors 里带字段名，前端可以直接标红。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from flask import request

from .errors import BizError

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def json_body() -> dict:
    """读取 JSON 请求体并要求顶层是对象；不是 JSON 或类型不对时抛 BizError(400)。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BizError(400, "请求体必须是 JSON 对象")
    return data


def fmt_time(value: Any) -> str | None:
    """把库里的时间转成接口约定的 'YYYY-MM-DD HH:mm:ss'。

    不转的后果：Flask 的 JSON 编码器会把 datetime 写成
    "Fri, 06 Nov 2026 02:15:23 GMT"（HTTP 日期格式），前端拿到的时间
    既不是约定的格式，也没法直接比较大小。
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (datetime, date)):
        return value.strftime(TIME_FORMAT)
    return str(value)


def require_fields(data: dict, fields: list[str]) -> None:
    """检查必填字段；缺失、None、纯空白都算空，抛 BizError(400, errors=[...])。

    一次收集所有缺失字段，前端可以一次提示完，不用逐个试。
    """
    errors = []
    for field in fields:
        value = data.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append({"field": field, "message": "不能为空"})
    if errors:
        raise BizError(400, "参数错误", errors=errors)


def int_arg(name: str, default: int, *, minimum: int | None = None, maximum: int | None = None) -> int:
    """读取查询串里的整数参数；缺省返回 default，不是整数或越界抛 BizError(400)。

    参数名会原样写进 errors.field，前端可以直接定位到出错的筛选项。
    空串按缺省处理：前端清空输入框时通常传 `?page=`。
    """
    raw = request.args.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": name, "message": "必须是整数"}]) from exc
    if minimum is not None and value < minimum:
        raise BizError(400, "参数错误", errors=[{"field": name, "message": f"不能小于 {minimum}"}])
    if maximum is not None and value > maximum:
        raise BizError(400, "参数错误", errors=[{"field": name, "message": f"不能大于 {maximum}"}])
    return value


def page_args(default_size: int = 10) -> tuple[int, int]:
    """分页参数固定口径：page >= 1，1 <= page_size <= 100，越界一律 400。"""
    return (
        int_arg("page", 1, minimum=1),
        int_arg("page_size", default_size, minimum=1, maximum=100),
    )


def path_id(value: str) -> int:
    """把路径里的 {id} 转成正整数；`/spots/abc` 这类脏路径给 400 而不是 404。"""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "id", "message": "必须是整数"}]) from exc
    if number <= 0:
        raise BizError(400, "参数错误", errors=[{"field": "id", "message": "必须是正整数"}])
    return number
