"""把 data/ 下的景点与讲解词 CSV 幂等导入数据库。

用法（项目根目录）：
    .venv\\Scripts\\python.exe apps/server/scripts/import_csv.py

约束：
- 景点按 name 判重；讲解词没有唯一键，按 (spot_id, title) 显式判重。
- 整个导入在一个事务里，任何一行失败整批回滚。
- 连续执行两次，CSV 的 10 个点位 / 12 条讲解词不重复插入（库里若有演示扩展点位，总数会更大）。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = SERVER_DIR.parents[1]
sys.path.insert(0, str(SERVER_DIR))

from app import create_app
from app.db import transaction


def read_csv(name: str) -> list[dict[str, str]]:
    """用 utf-8-sig 读取 CSV，消掉 Excel 可能带上的 BOM。"""
    path = ROOT_DIR / "data" / name
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _text(row: dict[str, str], key: str, default: str = "") -> str:
    value = row.get(key)
    return default if value is None else str(value).strip()


def _int(row: dict[str, str], key: str, default: int = 0) -> int:
    value = _text(row, key)
    return int(value) if value else default


def import_all() -> tuple[int, int, int, int]:
    """导入两份 CSV，返回 (新增景点, 新增讲解词, 景点总数, 讲解词总数)。"""
    spots = read_csv("scenic_spots.csv")
    guides = read_csv("guide_texts.csv")

    inserted_spots = 0
    inserted_guides = 0

    with create_app().app_context(), transaction() as cursor:
        spot_ids: dict[str, int] = {}

        for row in spots:
            name = _text(row, "name")
            if not name:
                raise ValueError("scenic_spots.csv 存在空 name")

            cursor.execute("SELECT id FROM scenic_spot WHERE name=%s", (name,))
            found = cursor.fetchone()
            if found:
                spot_ids[name] = int(found["id"])
                continue

            cursor.execute(
                """INSERT INTO scenic_spot
                   (name, category, district, lng, lat, address, open_time, ticket,
                    image, summary, description, status, is_recommend, sort_order)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    name,
                    _text(row, "category"),
                    _text(row, "district"),
                    float(_text(row, "lng")),
                    float(_text(row, "lat")),
                    _text(row, "address"),
                    _text(row, "open_time"),
                    _text(row, "ticket"),
                    _text(row, "image"),
                    _text(row, "summary"),
                    _text(row, "description"),
                    _int(row, "status", 1),
                    _int(row, "is_recommend", 0),
                    _int(row, "sort_order", 0),
                ),
            )
            spot_ids[name] = int(cursor.lastrowid)
            inserted_spots += 1

        for row in guides:
            spot_name = _text(row, "spot_name")
            title = _text(row, "title")
            if not spot_name or not title:
                raise ValueError("guide_texts.csv 存在空 spot_name 或 title")
            if spot_name not in spot_ids:
                raise ValueError(f"讲解词引用了不存在的景点：{spot_name}")

            spot_id = spot_ids[spot_name]
            cursor.execute(
                "SELECT id FROM guide_text WHERE spot_id=%s AND title=%s",
                (spot_id, title),
            )
            if cursor.fetchone():
                continue

            cursor.execute(
                """INSERT INTO guide_text (spot_id, title, content, source, sort_order)
                   VALUES (%s,%s,%s,%s,%s)""",
                (
                    spot_id,
                    title,
                    _text(row, "content"),
                    _text(row, "source"),
                    _int(row, "sort_order", 0),
                ),
            )
            inserted_guides += 1

        cursor.execute("SELECT COUNT(*) AS c FROM scenic_spot")
        spot_total = int(cursor.fetchone()["c"])
        cursor.execute("SELECT COUNT(*) AS c FROM guide_text")
        guide_total = int(cursor.fetchone()["c"])

    return inserted_spots, inserted_guides, spot_total, guide_total


def main() -> None:
    inserted_spots, inserted_guides, spot_total, guide_total = import_all()
    print(
        "导入完成："
        f"新增景点={inserted_spots}，新增讲解词={inserted_guides}；"
        f"scenic_spot={spot_total}，guide_text={guide_total}"
    )


if __name__ == "__main__":
    main()
