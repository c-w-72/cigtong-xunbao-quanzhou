"""一键初始化开发库：建库 → 执行迁移 → 创建默认管理员。

用法（项目根目录）：uv run python apps/server/scripts/init_db.py
分层位置：运维脚本，直接复用 app.config、migrate 与 create_admin。
依赖方向：scripts → app / migrate / create_admin；不经过 api。
关键约束：
- 需要数据库账号有 CREATE DATABASE 权限；只有库内权限时改用 migrate.py + create_admin.py。
- 不导入景点/讲解词数据；CSV 导入由你按 docs/02-开发实战指南.md 第 2 节自己写。
- 不会修改 0001_core.sql，只执行 db/migrations 下的现有迁移。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pymysql

SERVER_DIR = Path(__file__).resolve().parents[1]
# 脚本直接运行时 sys.path 只有 scripts/，补上 apps/server 才能 import app
sys.path.insert(0, str(SERVER_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import create_admin
import migrate
from app.config import settings

HINT = "请先按 README.md 第 1 节建库并授权，或让老师分配账号"


def _abort(message: str, exc: Exception) -> None:
    """打印失败原因和统一提示后以非 0 退出，让命令行调用方能感知失败。"""
    print(f"{message} {exc}", file=sys.stderr)
    print(HINT, file=sys.stderr)
    sys.exit(1)


def create_database() -> None:
    """创建库（已存在则跳过），字符集固定 utf8mb4。

    连不上或没有建库权限时给出可操作的提示并退出。副作用：在 MySQL 实例上建库。
    """
    try:
        conn = pymysql.connect(
            host=settings.db_host,
            port=settings.db_port,
            user=settings.db_user,
            password=settings.db_password,
            charset=settings.db_charset,
            autocommit=True,
        )
    except pymysql.MySQLError as exc:
        _abort(f"无法连接 MySQL {settings.db_host}:{settings.db_port}", exc)
    try:
        with conn.cursor() as cursor:
            # 库名来自配置而非用户输入；反引号防止库名与关键字冲突
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{settings.db_name}` "
                "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
        print(f"database ready: {settings.db_name}")
    except pymysql.MySQLError as exc:
        _abort(f"无法创建或打开数据库 {settings.db_name}", exc)
    finally:
        conn.close()


def main() -> None:
    """按建库 → 迁移 → 建管理员的顺序执行；任一步失败都会抛出并由脚本退出。"""
    create_database()
    migrate.up()
    create_admin.run()


if __name__ == "__main__":
    main()
