"""删除并重建当前配置的数据库，仅限开发环境。

用法（项目根目录）：uv run python apps/server/scripts/reset_db.py
分层位置：运维脚本，直接 DROP DATABASE 后调用 init_db.main()。
依赖方向：scripts → init_db / app.config。
关键约束：
- APP_ENV=production 时直接拒绝执行。
- 会丢失库里所有数据；确认没有要保留的内容再用。
- 重建后不导入 CSV 景点/讲解词。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pymysql

SERVER_DIR = Path(__file__).resolve().parents[1]
# 脚本直接运行时 sys.path 只有 scripts/，补上 apps/server 才能 import app
sys.path.insert(0, str(SERVER_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import init_db
from app.config import settings


def main() -> None:
    """删除 settings.db_name 指向的库，再执行建库、迁移、建管理员。

    副作用不可逆。建连时 autocommit=True，因为 DROP 是 DDL，不参与应用事务。
    """
    # 脚本层的最后一道闸，防止把生产库误删；不能替代真正隔离开发/生产环境
    if settings.is_production:
        raise SystemExit("生产环境禁止执行 reset_db.py")
    conn = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        charset=settings.db_charset,
        autocommit=True,
    )
    try:
        with conn.cursor() as cursor:
            # 库名来自配置而非请求输入；反引号防止库名与关键字冲突
            cursor.execute(f"DROP DATABASE IF EXISTS `{settings.db_name}`")
        print(f"database dropped: {settings.db_name}")
    finally:
        conn.close()
    init_db.main()


if __name__ == "__main__":
    main()
