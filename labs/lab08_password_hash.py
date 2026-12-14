"""动手实验 08：密码哈希与随机盐——为什么数据库里不能存明文或 MD5。

先猜一猜：
    同一个密码 `Admin@123456` 连续调用两次 `generate_password_hash`，结果会一模一样吗？

怎么跑（项目根目录）：
    uv run python labs/lab08_password_hash.py

试着改坏它：
    看看拆分出来的 `方法$盐$哈希` 三段，思考为什么登录时不能把用户输入再算一遍哈希用 `==` 比对，
    而必须调用 `check_password_hash(stored_hash, plain_password)`。

回到项目：apps/server/app/api/admin_auth.py 与 scripts/hash_password.py（见 docs/03-排错与自测.md 第 3 节）。
"""

import hashlib

from werkzeug.security import check_password_hash, generate_password_hash

PASSWORD = "Admin@123456"


def main() -> None:
    first = generate_password_hash(PASSWORD)
    second = generate_password_hash(PASSWORD)
    print("第一次哈希：", first)
    print("第二次哈希：", second)
    print("两次是否相同：", first == second, "← 因为每次生成了新的随机盐\n")

    print("check_password_hash 校验两次结果：", check_password_hash(first, PASSWORD), check_password_hash(second, PASSWORD))
    print("大小写错一位校验：", check_password_hash(first, "admin@123456"), "\n")

    method, salt, digest = first.split("$", 2)
    print(f"拆开看：方法={method} | 盐={salt[:12]}… | 摘要={digest[:16]}…\n")

    md5 = hashlib.md5(PASSWORD.encode()).hexdigest()
    print("反例 MD5（无盐、算得太快）：", md5)
    print("结论：存密码用 generate_password_hash，验密码用 check_password_hash，绝不用明文或 MD5。")


if __name__ == "__main__":
    main()
