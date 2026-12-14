"""图片上传的落盘与校验。

分层位置：基础设施层，被 api.admin_spots 调用；本模块不碰数据库。
依赖方向：upload → config / errors / response 无关；只依赖标准库与 Flask 的 FileStorage。
关键约束（上传四道关在真实实现里必须全做）：
1. 空文件 → 400；2. 超过 UPLOAD_MAX_MB → 413；
3. 扩展名不在白名单，或文件头与扩展名不符（伪造图片）→ 415；
4. 落盘文件名由服务端生成（uuid + 扩展名），不使用用户原始文件名，避免路径穿越与重名覆盖。
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import uuid4

from werkzeug.datastructures import FileStorage

from .config import settings
from .errors import BizError

# 白名单只放图片；按课程要求，伪装成 .jpg 的文本文件必须被 415 拦住
ALLOWED_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def _signature_ok(ext: str, blob: bytes) -> bool:
    """按文件头判断真实类型，防止把 .txt 改名成 .jpg 上传成功。"""
    if ext == ".png":
        return blob.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {".jpg", ".jpeg"}:
        return blob.startswith(b"\xff\xd8\xff")
    if ext == ".gif":
        return blob[:6] in {b"GIF87a", b"GIF89a"}
    if ext == ".webp":
        return blob[:4] == b"RIFF" and blob[8:12] == b"WEBP"
    return False


def save_image(file: FileStorage | None) -> dict:
    """校验并保存一张图片，返回 {url, filename, size}。

    错误：空文件 400、超限 413、扩展名或文件头不符 415，均由 errors.py 统一序列化。
    """
    if file is None or not (file.filename or "").strip():
        raise BizError(400, "请选择要上传的文件")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise BizError(415, "只支持 png / jpg / jpeg / gif / webp 图片")

    max_bytes = settings.upload_max_mb * 1024 * 1024
    # 多读 1 字节：读满上限还多出来就说明超限，不必把整个大文件读进内存
    blob = file.stream.read(max_bytes + 1)
    if not blob:
        raise BizError(400, "文件内容为空")
    if len(blob) > max_bytes:
        raise BizError(413, f"文件超过 {settings.upload_max_mb} MB 限制")
    if not _signature_ok(ext, blob):
        raise BizError(415, "文件内容与扩展名不符")

    folder = date.today().strftime("%Y%m")
    target_dir = settings.upload_dir / folder
    target_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid4().hex}{ext}"
    (target_dir / filename).write_bytes(blob)
    return {
        "url": f"/uploads/{folder}/{filename}",
        "filename": filename,
        "size": len(blob),
    }
