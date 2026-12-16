"""演示扩展数据：追加 6 个泉州世遗点位与各 1 条讲解词（幂等）。

用法（项目根目录）：
    .venv\\Scripts\\python.exe apps/server/scripts/seed_extra_spots.py

为什么单独一个脚本：
- 课程预置的 data/scenic_spots.csv 仍是 10 个点位、data/guide_texts.csv 仍是 12 条讲解词，
  import_csv.py 连续两次导入的 10/12 验收口径不受影响；
- 这 6 个点位只用于把“泉州：宋元中国的世界海洋商贸中心”的世遗点补得更完整，
  在库里追加，重复执行不会插重；
- 坐标取自公开资料（WGS84，约到小数点后 5 位），演示用；现场定位仍以景区实际坐标为准。
"""

from __future__ import annotations

import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVER_DIR))

from app import create_app
from app.db import transaction

EXTRA_SPOTS = [
    {
        "name": "市舶司遗址",
        "category": "遗址",
        "district": "鲤城区",
        "lng": 118.581975,
        "lat": 24.907381,
        "address": "泉州市鲤城区海滨街道水门社区（九一街附近）",
        "open_time": "以现场公告为准",
        "ticket": "免费开放（以现场公告为准）",
        "image": "/static/covers/shibosi.svg",
        "summary": "宋元时期管理海外贸易的官方机构遗址，是泉州港繁荣的直接见证。",
        "description": "市舶司是宋元朝廷管理海外贸易的机构，负责发放出海公凭、征收关税与管理蕃商。泉州市舶司遗址是泉州作为世界海洋商贸中心的重要实证。",
        "sort_order": 110,
        "guide": {
            "title": "一眼看懂：市舶司遗址",
            "content": "市舶司相当于宋代的“海关”：商船出海前要领公凭，回国后要报关纳税。泉州在北宋设立市舶司，说明这里当时是朝廷认可的重要海贸口岸。",
            "source": "公开资料整理",
        },
    },
    {
        "name": "德济门遗址",
        "category": "遗址",
        "district": "鲤城区",
        "lng": 118.58417,
        "lat": 24.89722,
        "address": "泉州市鲤城区天后路（天后宫南侧）",
        "open_time": "全天可参观（以现场公告为准）",
        "ticket": "免费开放",
        "image": "/static/covers/dejimen.svg",
        "summary": "宋元泉州城的南门遗址，是古城通往港口与商贸街区的重要门户。",
        "description": "德济门为宋元泉州城南门，城门内外连接着繁华的商贸街区与港口；遗址保留有城门、城墙等石构遗迹。",
        "sort_order": 120,
        "guide": {
            "title": "一眼看懂：德济门遗址",
            "content": "德济门是泉州古城的南门，进出城的商旅从这道门走向港口。门外不远就是天后宫，可以看到城市生活与海洋贸易紧紧连在一起。",
            "source": "公开资料整理",
        },
    },
    {
        "name": "泉州府文庙",
        "category": "文庙",
        "district": "鲤城区",
        "lng": 118.58556,
        "lat": 24.90889,
        "address": "泉州市鲤城区涂门街",
        "open_time": "以现场公告为准",
        "ticket": "以现场公告为准",
        "image": "/static/covers/fuwenmiao.svg",
        "summary": "东南地区规模较大的孔庙建筑群，体现儒家传统与海洋商贸城市的融合。",
        "description": "泉州府文庙始建于唐代，北宋太平兴国年间迁至今址，是古代泉州最高学府与祭孔场所；大成殿等主体建筑保存了宋代建筑风格。",
        "sort_order": 130,
        "guide": {
            "title": "一眼看懂：泉州府文庙",
            "content": "文庙是古代读书人祭孔、读书的地方。泉州府文庙规模大、保存好，说明这座以海贸闻名的城市同样重视儒学教育，多元文化在这里并存。",
            "source": "公开资料整理",
        },
    },
    {
        "name": "老君岩造像",
        "category": "石刻",
        "district": "丰泽区",
        "lng": 118.59333,
        "lat": 24.94778,
        "address": "泉州市丰泽区清源山风景名胜区",
        "open_time": "以景区公告为准",
        "ticket": "以景区公告为准",
        "image": "/static/covers/laojunyan.svg",
        "summary": "清源山下的宋代老君石雕造像，是我国现存最大的道教石雕之一。",
        "description": "老君岩造像位于清源山西峰罗山山麓，由一整块天然花岗岩雕成，为老子坐像，雕刻年代不晚于宋代，是泉州世界遗产的重要组成。",
        "sort_order": 140,
        "guide": {
            "title": "一眼看懂：老君岩造像",
            "content": "老君岩利用天然花岗岩雕成老子坐像，高约五米，是我国现存最大的道教石雕之一。到现场可以从山脚往上走，观察石像如何与山体融为一体。",
            "source": "公开资料整理",
        },
    },
    {
        "name": "伊斯兰教圣墓",
        "category": "墓葬",
        "district": "丰泽区",
        "lng": 118.62,
        "lat": 24.90681,
        "address": "泉州市丰泽区灵山景区",
        "open_time": "以现场公告为准",
        "ticket": "以现场公告为准",
        "image": "/static/covers/shengmu.svg",
        "summary": "我国现存最古老的伊斯兰教圣迹之一，见证泉州多元宗教与海丝交往。",
        "description": "泉州灵山圣墓安葬着唐代来华传教的两位阿拉伯先贤，墓上建有石构墓亭。明代郑和下西洋时曾到此行香，是海丝文化交流的重要遗迹。",
        "sort_order": 150,
        "guide": {
            "title": "一眼看懂：伊斯兰教圣墓",
            "content": "灵山圣墓在泉州东门外的灵山，安葬着唐代来泉传教的两位伊斯兰教先贤。它与清净寺一起，说明宋元泉州有许多来自不同地方的人共同生活、经商。",
            "source": "公开资料整理",
        },
    },
    {
        "name": "安平桥",
        "category": "桥梁",
        "district": "晋江市",
        "lng": 118.443667,
        "lat": 24.710139,
        "address": "晋江市安海镇兴安路（安海湾上）",
        "open_time": "全天开放（以现场公告为准）",
        "ticket": "免费开放",
        "image": "/static/covers/anpingqiao.svg",
        "summary": "全长约 2.2 公里的宋代梁式石桥，素有“天下无桥长此桥”之称。",
        "description": "安平桥又称五里桥，横跨安海湾，连接晋江安海与南安水头，是宋代泉州海外贸易交通网络的重要桥梁，也是世界遗产“泉州：宋元中国的世界海洋商贸中心”的遗产点之一。",
        "sort_order": 160,
        "guide": {
            "title": "一眼看懂：安平桥",
            "content": "安平桥又称五里桥，全长约 2255 米，桥墩用条石砌成，桥面铺着长条石板。宋代商船往来频繁，这座长桥把港口和内陆城镇连接起来。",
            "source": "公开资料整理",
        },
    },
]


def seed() -> tuple[int, int, int, int]:
    """追加扩展点位与讲解词，返回 (新增景点, 新增讲解词, 景点总数, 讲解词总数)。"""
    inserted_spots = 0
    inserted_guides = 0
    with create_app().app_context(), transaction() as cursor:
        for spot in EXTRA_SPOTS:
            cursor.execute("SELECT id FROM scenic_spot WHERE name=%s", (spot["name"],))
            found = cursor.fetchone()
            if found:
                spot_id = int(found["id"])
            else:
                cursor.execute(
                    """INSERT INTO scenic_spot
                       (name, category, district, lng, lat, address, open_time, ticket,
                        image, summary, description, status, is_recommend, sort_order)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        spot["name"],
                        spot["category"],
                        spot["district"],
                        spot["lng"],
                        spot["lat"],
                        spot["address"],
                        spot["open_time"],
                        spot["ticket"],
                        spot["image"],
                        spot["summary"],
                        spot["description"],
                        1,
                        0,
                        spot["sort_order"],
                    ),
                )
                spot_id = int(cursor.lastrowid)
                inserted_spots += 1

            guide = spot["guide"]
            cursor.execute(
                "SELECT id FROM guide_text WHERE spot_id=%s AND title=%s",
                (spot_id, guide["title"]),
            )
            if cursor.fetchone():
                continue
            cursor.execute(
                """INSERT INTO guide_text (spot_id, title, content, source, sort_order)
                   VALUES (%s,%s,%s,%s,%s)""",
                (spot_id, guide["title"], guide["content"], guide["source"], 1),
            )
            inserted_guides += 1

        cursor.execute("SELECT COUNT(*) AS c FROM scenic_spot")
        spot_total = int(cursor.fetchone()["c"])
        cursor.execute("SELECT COUNT(*) AS c FROM guide_text")
        guide_total = int(cursor.fetchone()["c"])
    return inserted_spots, inserted_guides, spot_total, guide_total


def main() -> None:
    inserted_spots, inserted_guides, spot_total, guide_total = seed()
    print(
        "扩展点位完成："
        f"新增景点={inserted_spots}，新增讲解词={inserted_guides}；"
        f"scenic_spot={spot_total}，guide_text={guide_total}"
    )


if __name__ == "__main__":
    main()
