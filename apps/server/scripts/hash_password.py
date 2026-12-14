"""生成 Werkzeug 密码哈希的小工具。

用法：uv run python apps/server/scripts/hash_password.py '你的密码'
用途：手工插入管理员或排查密码问题时对照哈希；不要把明文写进数据库或提交。
"""

from __future__ import annotations

import argparse

from werkzeug.security import generate_password_hash


def main() -> None:
    """解析命令行密码并打印哈希；只输出哈希，不写数据库。"""
    parser = argparse.ArgumentParser(description="生成 Werkzeug 密码哈希")
    parser.add_argument("password")
    args = parser.parse_args()
    print(generate_password_hash(args.password))


if __name__ == "__main__":
    main()
