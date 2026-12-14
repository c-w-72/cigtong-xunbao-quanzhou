"""动手实验 07：SQL 注入对照——为什么“拼字符串也能查出来”的写法绝不能用。

先猜一猜：
    用户在搜索框里输入 `' OR '1'='1`，拼字符串的 SQL 和参数化 `?`/`%s` 各会查出几条景点？

怎么跑（项目根目录）：
    uv run python labs/lab07_sqli.py

试着改坏它：
    把 ATTACK 改成 `'`（单个单引号），看拼字符串版本直接抛语法错误崩溃，而参数化版本稳如泰山。

回到项目：apps/server/app/repositories/*.py（MySQL 驱动用 %s 占位，见 docs/02-开发实战指南.md 第 2 节第 2 步）。
"""

import sqlite3

SEED = [
    ("洛阳桥", "桥梁", "洛江区"),
    ("开元寺", "寺院", "鲤城区"),
    ("天后宫", "宫庙", "鲤城区"),
]

ATTACK = "' OR '1'='1"


def build_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE scenic_spot (id INTEGER PRIMARY KEY, name TEXT, category TEXT, district TEXT)")
    conn.executemany("INSERT INTO scenic_spot (name, category, district) VALUES (?, ?, ?)", SEED)
    return conn


def unsafe(conn: sqlite3.Connection, keyword: str) -> list[tuple]:
    sql = f"SELECT name, district FROM scenic_spot WHERE name LIKE '%{keyword}%'"
    print("  实际执行的 SQL：", sql)
    return conn.execute(sql).fetchall()


def safe(conn: sqlite3.Connection, keyword: str) -> list[tuple]:
    sql = "SELECT name, district FROM scenic_spot WHERE name LIKE ?"
    params = (f"%{keyword}%",)
    print("  实际执行的 SQL：", sql, " params=", params)
    return conn.execute(sql, params).fetchall()


def main() -> None:
    conn = build_conn()
    for label, func in (("拼字符串（错）", unsafe), ("参数化（对）", safe)):
        print(f"{label}：输入 = {ATTACK}")
        rows = func(conn, ATTACK)
        print(f"  返回 {len(rows)} 行：{rows}\n")

    print("正常搜索（参数化）：")
    print(" ", safe(conn, "桥"))
    print("\n结论：任何用户输入都只能进 params 参数列表，永远不要用 f-string 拼进 SQL 条件。")


if __name__ == "__main__":
    main()
