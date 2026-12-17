"""生成 AR 识别卡：每个上架点位一张 PNG + 一份可打印 A4 PDF。

识别卡内容为 `citong-ar:spot:<点位id>`，AR 页（/static/ar/index.html）用摄像头扫描
二维码后，在实景画面上叠加讲解卡与「去盖章」入口，并自动把该点位设为地理导航目标。

用法（项目根目录）：
    .venv\\Scripts\\python.exe scripts/generate_ar_cards.py

依赖：qrcode、pillow（在 pyproject 的 dev 组里）；系统字体使用微软雅黑，缺失时退回黑体。
注意：点位 id 以当前数据库为准，换机重新导入后需重跑本脚本，否则二维码里的 id 会对不上。
"""

from __future__ import annotations

import sys
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parents[1]
SERVER_DIR = ROOT_DIR / "apps" / "server"
sys.path.insert(0, str(SERVER_DIR))

from app import create_app
from app.db import fetch_all

OUT_DIR = ROOT_DIR / "docs" / "附件" / "AR识别卡"
PDF_PATH = ROOT_DIR / "docs" / "附件" / "AR识别卡.pdf"

CARD_W, CARD_H = 620, 820
NAVY = "#0b3c5d"
TEAL = "#1f7a6e"
GOLD = "#e9c46a"
MUTED = "#5b6770"
LIGHT_MUTED = "#9ca3af"
PAPER = "#fffdf9"
CREAM = "#f7f3ea"

FONT_CANDIDATES = {
    "bold": [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf"],
    "regular": [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simsun.ttc"],
}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for candidate in FONT_CANDIDATES["bold" if bold else "regular"]:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def _qr_image(payload: str) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    return qr.make_image(fill_color=NAVY, back_color="#ffffff").convert("RGB")


def _make_card(spot: dict) -> Image.Image:
    img = Image.new("RGB", (CARD_W, CARD_H), "#ffffff")
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (6, 6, CARD_W - 6, CARD_H - 6), radius=26, fill=PAPER, outline=NAVY, width=6
    )
    draw.rounded_rectangle((18, 18, CARD_W - 18, 116), radius=20, fill=NAVY)
    draw.text((44, 40), "刺桐寻宝 · 泉州世遗研学", font=_font(27, bold=True), fill="#ffffff")
    draw.text(
        (CARD_W - 44, 44),
        "AR 识别卡",
        font=_font(23, bold=True),
        fill=GOLD,
        anchor="ra",
    )

    payload = f"citong-ar:spot:{spot['id']}"
    qr_img = _qr_image(payload)
    qr_x = (CARD_W - qr_img.width) // 2
    qr_y = 160
    draw.rounded_rectangle(
        (qr_x - 14, qr_y - 14, qr_x + qr_img.width + 14, qr_y + qr_img.height + 14),
        radius=18,
        fill="#ffffff",
        outline="#e7e0d2",
        width=3,
    )
    img.paste(qr_img, (qr_x, qr_y))

    name_y = 610
    draw.text(
        (CARD_W // 2, name_y),
        spot["name"],
        font=_font(40, bold=True),
        fill=NAVY,
        anchor="mm",
    )
    draw.text(
        (CARD_W // 2, name_y + 52),
        f"{spot.get('district') or ''} · {spot.get('category') or ''}",
        font=_font(22),
        fill=MUTED,
        anchor="mm",
    )
    draw.text(
        (CARD_W // 2, name_y + 90),
        f"点位编号 {spot['id']}",
        font=_font(18),
        fill=LIGHT_MUTED,
        anchor="mm",
    )
    draw.text(
        (CARD_W // 2, CARD_H - 64),
        "用手机打开「AR 实景」→ 对准此码",
        font=_font(20),
        fill=TEAL,
        anchor="mm",
    )
    return img


def _build_pdf(cards: list[tuple[dict, Image.Image]]) -> None:
    """A4 竖版 3×3 排布，每页 9 张；150dpi 下 1240×1754。"""
    page_w, page_h = 1240, 1754
    card_w, card_h = 380, 502
    margin_x, margin_y, gap = 30, 24, 20
    pages: list[Image.Image] = []
    for page_index in range(0, len(cards), 9):
        page = Image.new("RGB", (page_w, page_h), "#ffffff")
        page_draw = ImageDraw.Draw(page)
        group = cards[page_index : page_index + 9]
        for index, (_spot, card) in enumerate(group):
            row, col = divmod(index, 3)
            thumb = card.resize((card_w, card_h), Image.Resampling.LANCZOS)
            x = margin_x + col * (card_w + gap)
            y = margin_y + row * (card_h + gap)
            page.paste(thumb, (x, y))
        total_pages = (len(cards) + 8) // 9
        page_draw.text(
            (page_w // 2, page_h - 46),
            f"刺桐寻宝 · 泉州世遗研学 · AR 识别卡（第 {page_index // 9 + 1}/{total_pages} 页）",
            font=_font(24),
            fill=MUTED,
            anchor="mm",
        )
        pages.append(page)
    pages[0].save(
        PDF_PATH,
        save_all=True,
        append_images=pages[1:],
        resolution=150.0,
    )


def main() -> None:
    with create_app().app_context():
        spots = fetch_all(
            "SELECT id, name, district, category FROM scenic_spot "
            "WHERE status = 1 ORDER BY sort_order, id"
        )
    if not spots:
        raise SystemExit("没有上架点位，先导入 data/ 或执行 seed_extra_spots.py")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("ar-card-*.png"):
        old.unlink()

    cards: list[tuple[dict, Image.Image]] = []
    lines = ["# AR 识别卡清单", "", "| 点位 | 点位 ID | 识别内容 | 卡片文件 |", "|---|---|---|---|"]
    for spot in spots:
        card = _make_card(spot)
        filename = f"ar-card-{spot['id']}.png"
        card.save(OUT_DIR / filename)
        cards.append((spot, card))
        lines.append(
            f"| {spot['name']} | {spot['id']} | `citong-ar:spot:{spot['id']}` | `{filename}` |"
        )
    _build_pdf(cards)
    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"生成识别卡 {len(cards)} 张 -> {OUT_DIR}")
    print(f"A4 打印版：{PDF_PATH}")


if __name__ == "__main__":
    main()
