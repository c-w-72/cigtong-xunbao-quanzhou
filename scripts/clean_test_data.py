"""清理验收脚本留下的测试数据。

验收脚本 scripts/acceptance_check.py 每次会用一个 `aaaaaaaa-…` 开头的设备跑完整流程，
并可能留下临时点位（`__ACC__` 前缀）。这个脚本按前缀清掉它们，保留真实点位与演示学生。

用法（项目根目录）：
    .venv\\Scripts\\python.exe scripts/clean_test_data.py
    .venv\\Scripts\\python.exe scripts/clean_test_data.py --dry-run   # 只统计不删除
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1] / "apps" / "server"
sys.path.insert(0, str(SERVER_DIR))

from app import create_app  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import execute, fetch_all  # noqa: E402

DEVICE_LIKE = "aaaaaaaa-%"
SPOT_LIKE = "__ACC__%"


def main() -> int:
    parser = argparse.ArgumentParser(description="清理验收遗留的测试设备与临时点位")
    parser.add_argument("--dry-run", action="store_true", help="只统计，不真正删除")
    args = parser.parse_args()

    # db 模块的连接挂在 flask.g 上，脚本里必须自己进 app context
    with create_app().app_context():
        devices = fetch_all(
            "SELECT id, device_id FROM `user` WHERE device_id LIKE %s", (DEVICE_LIKE,)
        )
        spots = fetch_all("SELECT id, name FROM scenic_spot WHERE name LIKE %s", (SPOT_LIKE,))
        print(f"数据库：{settings.db_name}；测试设备 {len(devices)} 个；临时点位 {len(spots)} 个")

        if args.dry_run:
            for row in devices:
                print("  device", row["device_id"])
            for row in spots:
                print("  spot", row["name"])
            return 0

        for row in devices:
            user_id = row["id"]
            for table in ("chat_log", "checkin", "favorite"):
                execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,))
            execute("DELETE FROM `user` WHERE id = %s", (user_id,))
        for row in spots:
            spot_id = row["id"]
            for table in ("chat_log", "checkin", "favorite", "guide_text"):
                execute(f"DELETE FROM {table} WHERE spot_id = %s", (spot_id,))
            execute("DELETE FROM scenic_spot WHERE id = %s", (spot_id,))

    print(f"已清理：设备 {len(devices)} 个、点位 {len(spots)} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
