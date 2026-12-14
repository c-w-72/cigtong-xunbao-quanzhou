"""数据库迁移命令：status / up / create / baseline。

用法（项目根目录）：
    uv run python apps/server/scripts/migrate.py status
    uv run python apps/server/scripts/migrate.py up
    uv run python apps/server/scripts/migrate.py create "add some column"
    uv run python apps/server/scripts/migrate.py baseline

分层位置：运维脚本，读 db/migrations/*.sql 与 schema_migrations 表。
依赖方向：scripts → app.config / sql_utils；不经过 api。
关键约束：
- 只追加新迁移；已执行文件一旦改动，checksum 不一致会拒绝继续。
- 按文件名字典序执行；文件名必须是 NNNN_描述.sql。
- MySQL DDL 自动提交，没有 down，也没有整体回滚；失败后按 docs/03-排错与自测.md 排查清理。
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = SERVER_DIR.parents[1]
# 脚本直接运行时 sys.path 只有 scripts/，补上 apps/server 才能 import app
sys.path.insert(0, str(SERVER_DIR))

from app.config import settings
from sql_utils import split_sql

MIGRATIONS_DIR = ROOT_DIR / "db" / "migrations"


def connect():
    """迁移专用连接：指定库、DictCursor、关闭自动提交、会话时区固定东八区。"""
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


def ensure_table(conn) -> None:
    """确保 schema_migrations 存在，记录版本、名称、校验和、执行时间与耗时。"""
    with conn.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
              version VARCHAR(20) NOT NULL,
              name VARCHAR(200) NOT NULL,
              checksum CHAR(64) NOT NULL,
              applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
              execution_ms INT NOT NULL DEFAULT 0,
              PRIMARY KEY (version)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
            """
        )
    conn.commit()


def files() -> list[Path]:
    """按文件名排序返回所有迁移 SQL；这个顺序就是执行顺序。"""
    return sorted(MIGRATIONS_DIR.glob("*.sql"), key=lambda item: item.name)


def meta(path: Path) -> tuple[str, str]:
    """从文件名解析 (version, name)；不符合 NNNN_描述.sql 时抛 RuntimeError。"""
    match = re.match(r"^(\d+)_(.+)\.sql$", path.name)
    if not match:
        raise RuntimeError(f"迁移文件名不规范: {path.name}")
    return match.group(1), match.group(2)


def checksum(path: Path) -> str:
    """计算文件内容的 SHA-256，用来发现“已执行迁移又被改过”。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def applied_map(conn) -> dict[str, dict]:
    """读取已执行迁移，返回 {version: row}，供 status / up / baseline 比对。"""
    with conn.cursor() as cursor:
        cursor.execute("SELECT * FROM schema_migrations")
        return {row["version"]: row for row in cursor.fetchall()}


def status() -> None:
    """打印每个迁移的状态：pending / applied，以及 checksum 是 OK 还是 CHANGED。

    只读，不改库。
    """
    conn = connect()
    try:
        ensure_table(conn)
        applied = applied_map(conn)
        print(f"数据库: {settings.db_name}  迁移目录: {MIGRATIONS_DIR}")
        for path in files():
            version, name = meta(path)
            row = applied.get(version)
            state = "applied" if row else "pending"
            marker = "OK" if row and row["checksum"] == checksum(path) else ("CHANGED" if row else "PENDING")
            when = row["applied_at"].strftime("%Y-%m-%d %H:%M:%S") if row else "-"
            print(f"[{state:7}] {version} {name:40} checksum={marker:7} {when}")
    finally:
        conn.close()


def up(verbose: bool = True) -> int:
    """按顺序执行尚未记录的迁移，返回本次执行条数。

    每条迁移执行完，把结构变更与 schema_migrations 记录一起提交；任一语句失败
    则回滚该条并抛出。注意 MySQL 的 DDL 会隐式提交，失败仍可能留下半成品。
    """
    conn = connect()
    applied_count = 0
    try:
        ensure_table(conn)
        applied = applied_map(conn)
        for path in files():
            version, name = meta(path)
            digest = checksum(path)
            existing = applied.get(version)
            if existing:
                # 改了历史迁移会让其他机器/同学的校验失败；正确做法是新增迁移修正
                if existing["checksum"] != digest:
                    raise RuntimeError(
                        f"迁移 {path.name} 已执行但内容已变化；请新增迁移修复，不要修改历史迁移"
                    )
                if verbose:
                    print(f"skip   {version} {name}")
                continue
            # 一个文件可能有多条语句，先拆再逐条执行，报错时能定位到文件
            statements = split_sql(path.read_text(encoding="utf-8"))
            started = time.perf_counter()
            if verbose:
                print(f"apply  {version} {name} ({len(statements)} statements)")
            try:
                with conn.cursor() as cursor:
                    for statement in statements:
                        cursor.execute(statement)
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    cursor.execute(
                        """
                        INSERT INTO schema_migrations
                          (version, name, checksum, execution_ms)
                        VALUES (%s,%s,%s,%s)
                        """,
                        (version, name, digest, elapsed_ms),
                    )
                # 版本记录与结构变更一起提交；DDL 本身自动提交，失败时需按文档手动清理
                conn.commit()
                applied_count += 1
            except Exception:
                conn.rollback()
                raise
        if verbose:
            print(f"done   applied={applied_count} total={len(files())}")
        return applied_count
    finally:
        conn.close()


def baseline() -> None:
    """把磁盘上还没记录的迁移标记成已执行，但不执行 SQL。

    只用于“库结构已就绪、schema_migrations 为空”的场景。判断错会跳过真正需要的
    建表，后面所有接口都会报 Table doesn't exist；用前先核对表结构。
    """
    conn = connect()
    try:
        ensure_table(conn)
        applied = applied_map(conn)
        for path in files():
            version, name = meta(path)
            if version in applied:
                continue
            with conn.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO schema_migrations (version, name, checksum) VALUES (%s,%s,%s)",
                    (version, name, checksum(path)),
                )
            print(f"baseline {version} {name}")
        conn.commit()
    finally:
        conn.close()


def create(name: str) -> None:
    """生成下一个编号的迁移文件并写入模板；只建文件，不执行 SQL。

    name 会转成文件名里的 slug；中文保留，空格和符号换成下划线。
    """
    MIGRATIONS_DIR.mkdir(parents=True, exist_ok=True)
    numbers = []
    for path in files():
        match = re.match(r"^(\d+)_", path.name)
        if match:
            numbers.append(int(match.group(1)))
    # 编号取现有最大值 +1，不按已执行记录算，避免删文件后编号回退
    next_number = max(numbers, default=0) + 1
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "_", name.strip()).strip("_") or "change"
    path = MIGRATIONS_DIR / f"{next_number:04d}_{slug}.sql"
    path.write_text(
        f"-- {next_number:04d} {name}\nSET NAMES utf8mb4;\n\n-- 在这里编写你的结构变更\n",
        encoding="utf-8",
    )
    print(f"created {path}")


def main() -> None:
    """命令行入口：解析子命令并调用对应的迁移函数。"""
    parser = argparse.ArgumentParser(description="海丝智游数据库迁移")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("up")
    sub.add_parser("baseline")
    create_parser = sub.add_parser("create")
    create_parser.add_argument("name")
    args = parser.parse_args()

    if args.command == "status":
        status()
    elif args.command == "up":
        up()
    elif args.command == "baseline":
        baseline()
    elif args.command == "create":
        create(args.name)


if __name__ == "__main__":
    main()
