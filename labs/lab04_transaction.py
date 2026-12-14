"""动手实验 04：事务提交点——为什么 transaction() 块里不能再自己 commit。

先猜一猜：
    场景一：插入两条数据后第 3 步抛异常，表里最后剩几条？
    场景二：第 1 条插入后手痒调用了一次 conn.commit()，后面抛异常时 rollback 能撤回第 1 条吗？

怎么跑（项目根目录）：
    uv run python labs/lab04_transaction.py

试着改坏它：
    把 transaction() 里的 `conn.rollback()` 注释掉再跑场景一，看看未回滚的脏数据会发生什么。

回到项目：apps/server/app/db.py 的 transaction() 与 import_csv.py（见 docs/02-开发实战指南.md 第 1、2 节）。
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

CREATE = "CREATE TABLE checkin (id INTEGER PRIMARY KEY, spot TEXT NOT NULL)"


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(CREATE)
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Cursor]:
    cursor = conn.cursor()
    try:
        yield cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()


def count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM checkin").fetchone()[0]


def main() -> None:
    print("场景一：三条写操作，第三条抛异常")
    conn = connect()
    try:
        with transaction(conn) as cur:
            cur.execute("INSERT INTO checkin (spot) VALUES (?)", ("洛阳桥",))
            cur.execute("INSERT INTO checkin (spot) VALUES (?)", ("开元寺",))
            raise RuntimeError("第三条写失败（模拟唯一键冲突）")
    except RuntimeError as exc:
        print("  捕获异常：", exc)
    print(f"  表里留下 {count(conn)} 条 —— 前两条一起回滚了\n")
    conn.close()

    print("场景二：块里自己 commit 过一条，再抛异常")
    conn = connect()
    try:
        with transaction(conn) as cur:
            cur.execute("INSERT INTO checkin (spot) VALUES (?)", ("洛阳桥",))
            conn.commit()  # 坑就在这里：提前提交后，外层 rollback 管不到它
            cur.execute("INSERT INTO checkin (spot) VALUES (?)", ("开元寺",))
            raise RuntimeError("后面的写失败了")
    except RuntimeError as exc:
        print("  捕获异常：", exc)
    print(f"  表里留下 {count(conn)} 条 —— 提前提交的那条回不来了\n")
    conn.close()
    print("结论：一个事务只留一个提交点，整批要么全进库、要么全撤回。")


if __name__ == "__main__":
    main()
