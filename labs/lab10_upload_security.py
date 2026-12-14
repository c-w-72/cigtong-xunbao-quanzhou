"""动手实验 10：文件上传四道关——扩展名伪造、文件头魔数、大小上限与路径穿越。

先猜一猜：
    把一段纯文本改成 `fake.jpg` 上传，只检查 `.endswith('.jpg')` 能拦住吗？
    用户上传名为 `../../evil.png` 的文件时，直接用 `upload_dir / file.filename` 会写到哪去？

怎么跑（项目根目录）：
    uv run python labs/lab10_upload_security.py

试着改坏它：
    把 MAX_BYTES 改小成 10，观察正常 PNG 如何触发 HTTP 413。

回到项目：任务二图片上传 POST /api/admin/upload（见 docs/02-开发实战指南.md 第 4.1 节）。
"""

from __future__ import annotations

import io
from pathlib import Path
from uuid import uuid4

ALLOWED_SUFFIX = {".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 5 * 1024 * 1024

MAGIC_PREFIXES: dict[str, tuple[bytes, ...]] = {
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".webp": (b"RIFF",),
}


def check_upload(filename: str, raw: bytes) -> tuple[int, str]:
    if not filename:
        return 400, "未选择文件"

    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIX:
        return 415, f"扩展名不允许：{suffix or '(无)'}"

    stream = io.BytesIO(raw)
    stream.seek(0, io.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    if size == 0:
        return 400, "文件是空的"
    if size > MAX_BYTES:
        return 413, f"文件大小 {size} 字节超出上限 {MAX_BYTES}"

    header = stream.read(12)
    stream.seek(0)
    valid_magic = any(header.startswith(sig) for sig in MAGIC_PREFIXES[suffix])
    if suffix == ".webp":
        valid_magic = header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    if not valid_magic:
        return 415, "文件头魔数不符（疑似改后缀伪造图片）"

    return 200, f"校验通过 → 随机落盘名 /uploads/{uuid4().hex}{suffix}"


def main() -> None:
    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    cases = [
        ("正常 PNG", "luoyangqiao.png", valid_png),
        ("txt 改后缀伪造 jpg", "fake.jpg", b"plain text pretending to be jpg"),
        ("脚本文件", "shell.py", b"print('hi')"),
        ("0 字节空文件", "empty.png", b""),
        ("超 5MB 文件", "huge.png", valid_png + b"0" * (6 * 1024 * 1024)),
        ("带 ../ 的文件名", "../../evil.png", valid_png),
    ]
    for label, filename, payload in cases:
        code, msg = check_upload(filename, payload)
        print(f"[{code}] {label:<18} | 原名={filename:<18} | {msg}")

    upload_dir = Path("/srv/app/uploads")
    print("\n路径穿越对照：")
    print(f"  直接拼原名 → {(upload_dir / '../../evil.png').resolve()} （已越出上传目录！）")
    print(f"  用 uuid4() → {(upload_dir / (uuid4().hex + '.png')).resolve()}")


if __name__ == "__main__":
    main()
