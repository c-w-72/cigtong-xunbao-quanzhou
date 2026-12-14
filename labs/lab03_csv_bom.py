"""动手实验 03：CSV 导出的两个坑——UTF-8 BOM 与 Excel 公式注入。

先猜一猜：
    同样是 UTF-8 编码，为什么加了 `\\ufeff` 的文件前 3 字节会多出 `EF BB BF`？
    如果用户把昵称改成 `=1+1` 或 `=cmd|...`，直接导出成 CSV 会发生什么？

怎么跑（项目根目录）：
    uv run python labs/lab03_csv_bom.py

试着改坏它：
    用 Excel 双击打开生成的四个文件，对比 with_bom / without_bom 和 injected / injected_unsafe。

回到项目：任务一 CSV 导入（utf-8-sig）与任务三打卡 CSV 导出（见 docs/02-开发实战指南.md 第 2 节第 1 步、第 4.3 节）。
"""

import csv
import io
import tempfile
from pathlib import Path

ROWS = [
    ["景点", "用户", "打卡时间", "距离(米)"],
    ["洛阳桥", "游客A", "2026-12-20 09:30:00", "38"],
    ["开元寺", "游客B", "2026-12-20 10:02:00", "412"],
]

DANGEROUS_PREFIX = ("=", "+", "-", "@")


def sanitize(value: str) -> str:
    """以公式符号开头时前置单引号，让表格软件按纯文本展示。"""
    text = "" if value is None else str(value)
    if text[:1] in DANGEROUS_PREFIX:
        return "'" + text
    return text


def build_csv(rows: list[list[str]], *, bom: bool, sanitize_cells: bool) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    for row in rows:
        if sanitize_cells:
            row = [sanitize(item) for item in row]
        writer.writerow(row)
    body = buffer.getvalue()
    return ("\ufeff" + body) if bom else body


def main() -> None:
    target = Path(tempfile.mkdtemp(prefix="haisi-lab-csv-"))
    cases = [
        ("with_bom.csv", {"bom": True, "sanitize_cells": True}, ROWS),
        ("without_bom.csv", {"bom": False, "sanitize_cells": True}, ROWS),
        ("injected.csv", {"bom": True, "sanitize_cells": True}, [*ROWS, ["=1+1", "+2+2", "@sum(1)", "-2"]]),
        ("injected_unsafe.csv", {"bom": True, "sanitize_cells": False}, [*ROWS, ["=1+1", "+2+2", "@sum(1)", "-2"]]),
    ]
    for name, options, rows in cases:
        path = target / name
        path.write_text(build_csv(rows, **options), encoding="utf-8", newline="")
        head = path.read_bytes()[:3]
        print(f"{name:<22} 前 3 字节 {head.hex(' ').upper():<12} {path}")

    print("\n说明：EF BB BF 就是 UTF-8 BOM；对比 injected.csv 与 injected_unsafe.csv 里的 =1+1。")


if __name__ == "__main__":
    main()
