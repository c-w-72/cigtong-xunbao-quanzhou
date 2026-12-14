"""admin 表的查询与写入。

分层位置：repository 层，只关心 SQL 与“数据库行 → 接口字段”的映射。
依赖方向：auth / api / scripts → 本模块 → db / utils。
关键约束：
- password_hash 默认不返回，只有登录和改密显式 with_hash=True 才带出。
- last_login_time、create_time 统一经 fmt_time 转成接口约定的时间字符串。
"""

from __future__ import annotations

from ..db import execute, fetch_one
from ..utils import fmt_time


def _row(row: dict | None, *, with_hash: bool = False) -> dict | None:
    """把数据库行裁成接口字段；with_hash=True 时才附加 password_hash。

    默认不返回哈希，避免普通查询把敏感字段带进响应或日志。
    """
    if not row:
        return None
    data = {
        "id": row["id"],
        "username": row["username"],
        "name": row["name"],
        "status": row["status"],
        "last_login_time": fmt_time(row["last_login_time"]),
        "create_time": fmt_time(row["create_time"]),
    }
    if with_hash:
        data["password_hash"] = row["password_hash"]
    return data


def get_by_username(username: str, *, with_hash: bool = False) -> dict | None:
    """按用户名查管理员，找不到返回 None；登录流程用，with_hash=True 才带密码哈希。"""
    return _row(
        fetch_one("SELECT * FROM admin WHERE username=%s", (username,)),
        with_hash=with_hash,
    )


def get_by_id(admin_id: int, *, with_hash: bool = False) -> dict | None:
    """按主键查管理员，找不到返回 None；鉴权每次请求都用它回查账号状态。"""
    return _row(
        fetch_one("SELECT * FROM admin WHERE id=%s", (admin_id,)),
        with_hash=with_hash,
    )


def touch_login(admin_id: int) -> None:
    """把 last_login_time 更新为数据库当前时间；独立写操作，会立即提交。"""
    execute("UPDATE admin SET last_login_time=NOW() WHERE id=%s", (admin_id,))


def set_password(admin_id: int, password_hash: str) -> None:
    """写入新的密码哈希；调用方负责验证旧密码并生成哈希。会立即提交。"""
    execute("UPDATE admin SET password_hash=%s WHERE id=%s", (password_hash, admin_id))
