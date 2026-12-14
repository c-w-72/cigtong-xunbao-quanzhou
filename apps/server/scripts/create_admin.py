"""创建脚手架默认管理员。

用法（项目根目录）：uv run python apps/server/scripts/create_admin.py
分层位置：运维脚本，直连数据库，不经过 api。
依赖方向：scripts → app.config；只写 admin 表。
关键约束：
- 按 username 判重，已存在就跳过，不会重置别人改过的密码。
- 密码只写 Werkzeug 哈希，不落明文；默认密码仅用于第一次登录，登录后请修改。
- 两个默认账号权限相同；脚手架没有角色体系。
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor
from werkzeug.security import generate_password_hash

SERVER_DIR = Path(__file__).resolve().parents[1]
# 脚本直接运行时 sys.path 只有 scripts/，补上 apps/server 才能 import app
sys.path.insert(0, str(SERVER_DIR))

from app.config import settings

# 脚手架只留两个管理员账号，admin 用于日常登录，admin2 用于验证多账号场景。
DEFAULT_ADMINS: tuple[tuple[str, str, str], ...] = (
    ("admin", "Admin@123456", "系统管理员"),
    ("admin2", "Admin2@123456", "备用管理员"),
)


def connect():
    """建管理员专用连接：指定库、DictCursor、关闭自动提交、会话时区固定东八区。"""
    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
        charset=settings.db_charset,
        cursorclass=DictCursor,
        autocommit=False,
        init_command="SET time_zone = '+08:00'",
    )


def ensure_admin(cursor, username: str, password: str, name: str) -> None:
    """用户名不存在时插入管理员；已存在则跳过，避免覆盖现有密码。

    cursor 由调用方提供，必须处在 run() 的事务里；本函数不自己提交。
    """
    cursor.execute("SELECT id FROM admin WHERE username=%s", (username,))
    if cursor.fetchone():
        print(f"admin exists: {username}")
        return
    cursor.execute(
        "INSERT INTO admin (username, password_hash, name, status) VALUES (%s,%s,%s,1)",
        (username, generate_password_hash(password), name),
    )
    print(f"admin created: {username}")


def run(admins: Sequence[tuple[str, str, str]] = DEFAULT_ADMINS) -> None:
    """依次确保默认管理员存在，最后统一提交。

    参数 admins 可换成自定义列表复用。任何异常都会回滚并抛出。
    副作用：写入 admin 表。
    """
    conn = connect()
    try:
        with conn.cursor() as cursor:
            for username, password, name in admins:
                ensure_admin(cursor, username, password, name)
        # 循环里共用同一个事务；中途失败不会留下半个账号
        conn.commit()
        accounts = "、".join(f"{username} / {password}" for username, password, _ in admins)
        print(f"default accounts: {accounts}")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    run()
