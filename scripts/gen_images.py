#!/usr/bin/env python3
"""Generate the Open Graph cover and per-post thumbnails (1200x630 PNG).

    python3 scripts/gen_images.py
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "static" / "img"
THUMB_DIR = IMG_DIR / "thumbs"

FONT_DIR = Path("/usr/share/fonts/truetype/liberation")

DEEP = (22, 56, 45)
DEEP_2 = (29, 71, 56)
MINT = (159, 211, 189)
WHITE = (255, 255, 255)
SOFT = (200, 215, 207)
LINE = (52, 92, 77)
GOLD = (226, 190, 120)


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list:
    words = text.split()
    lines: list = []
    cur = ""
    for word in words:
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_chart_motif(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int) -> None:
    """Subtle rising candlestick motif drawn in the right side of the card."""
    step = 46
    n = 11
    heights = [0.30, 0.42, 0.38, 0.52, 0.47, 0.60, 0.55, 0.68, 0.62, 0.78, 0.88]
    for i in range(n):
        cx = x1 - (n - 1 - i) * step
        base = y1 - (heights[i]) * (y1 - y0)
        body_h = 26 + (i % 3) * 6
        top = int(base - body_h / 2)
        bot = int(base + body_h / 2)
        up = i >= 1
        color = LINE if i < 8 else MINT
        draw.line([(cx, top - 14), (cx, bot + 14)], fill=color, width=3)
        if up:
            draw.rectangle([cx - 7, top, cx + 7, bot], fill=color)
    # trend line
    pts = []
    for i in range(n):
        cx = x1 - (n - 1 - i) * step
        pts.append((cx, int(y1 - heights[i] * (y1 - y0))))
    draw.line(pts, fill=MINT, width=4, joint="curve")


def base_card() -> tuple:
    img = Image.new("RGB", (1200, 630), DEEP)
    draw = ImageDraw.Draw(img)
    # right-side subtle panel
    draw.rectangle([760, 0, 1200, 630], fill=DEEP_2)
    draw_chart_motif(draw, 800, 250, 1150, 520)
    # thin frame lines
    draw.rectangle([0, 0, 1199, 629], outline=LINE, width=1)
    return img, draw


def brand_mark(draw: ImageDraw.ImageDraw, x: int, y: int, size: int = 40) -> None:
    draw.rounded_rectangle([x, y, x + size, y + size], radius=8, fill=MINT)
    draw.line([(x + 8, y + size - 12), (x + 16, y + size - 22), (x + 23, y + size - 16),
               (x + size - 9, y + 10)], fill=DEEP, width=4, joint="curve")
    draw.ellipse([x + size - 13, y + 6, x + size - 5, y + 14], fill=DEEP)


def footer_line(draw: ImageDraw.ImageDraw, text: str) -> None:
    draw.text((64, 566), text, font=font("LiberationSans-Bold.ttf", 20), fill=SOFT)
    draw.text((1200 - 64, 566), "moneycalus.com", font=font("LiberationSans-Bold.ttf", 20),
              fill=MINT, anchor="ra")


def make_og_cover() -> None:
    img, draw = base_card()
    brand_mark(draw, 64, 62, 46)
    draw.text((126, 66), "MoneyCal US", font=font("LiberationSans-Bold.ttf", 34), fill=WHITE)

    kicker = font("LiberationSans-Bold.ttf", 19)
    draw.text((64, 170), "US STOCKS  ·  BREAKOUTS  ·  LIQUIDITY", font=kicker, fill=MINT)

    title_f = font("LiberationSans-Bold.ttf", 64)
    draw.text((64, 214), "The breakout is the signal.", font=title_f, fill=WHITE)
    draw.text((64, 288), "The numbers make the call.", font=title_f, fill=MINT)

    sub = font("LiberationSans-Regular.ttf", 25)
    lines = wrap(draw, "Daily market scans, SEC financials, and Fed data. Every number dated and sourced.", sub, 600)
    y = 396
    for ln in lines:
        draw.text((64, y), ln, font=sub, fill=SOFT)
        y += 34

    footer_line(draw, "Independent US stock research")
    img.save(IMG_DIR / "og-cover.png", optimize=True)


def make_post_thumb(slug: str, eyebrow: str, title_lines: list, stats: list, accent: tuple = MINT) -> None:
    img, draw = base_card()
    brand_mark(draw, 64, 54, 40)
    draw.text((118, 58), "MoneyCal US", font=font("LiberationSans-Bold.ttf", 28), fill=WHITE)

    draw.text((64, 158), eyebrow.upper(), font=font("LiberationSans-Bold.ttf", 19), fill=accent)

    title_f = font("LiberationSans-Bold.ttf", 52)
    y = 204
    for ln in title_lines:
        draw.text((64, y), ln, font=title_f, fill=WHITE)
        y += 62

    # stat pills
    pill_f = font("LiberationSans-Bold.ttf", 22)
    x = 64
    py = 486
    for label in stats:
        w = int(draw.textlength(label, font=pill_f)) + 28
        if x + w > 706:
            break
        draw.rounded_rectangle([x, py, x + w, py + 48], radius=8, fill=DEEP_2, outline=LINE, width=2)
        draw.text((x + 14, py + 11), label, font=pill_f, fill=accent)
        x += w + 10

    footer_line(draw, slug + " · moneycalus.com")
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    img.save(THUMB_DIR / (slug + ".png"), optimize=True)


def main() -> None:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    make_og_cover()
    make_post_thumb(
        "vtrs-breakout-pullback-analysis",
        "Breakout Pullback · Viatris (VTRS)",
        ["Breakout on 1.68x volume.", "FY2025 net loss: $3.51B."],
        ["$19.52 close", "BOS $19.51", "1.68x volume", "R:R 1:4.30"],
    )
    make_post_thumb(
        "us-m2-money-supply-record-2026-11",
        "US Macro · Federal Reserve H.6",
        ["US M2 hits a record", "$23.62 trillion."],
        ["+0.39% MoM", "+6.16% YoY", "19 months up", "FRED: record"],
    )
    make_post_thumb(
        "ice-breakout-pullback-analysis",
        "Breakout Pullback · Intercontinental Exchange (ICE)",
        ["Breakout on 1.50x volume.", "Profitable, but above the zone."],
        ["$181.88 close", "BOS $181.57", "1.50x volume", "R:R 1:2.13"],
    )
    make_post_thumb(
        "whanin-pharmaceutical-016580-breakout-low-pbr",
        "Korean Stocks · Whanin Pharmaceutical (016580)",
        ["Operating profit up 115%.", "Trading at half of book."],
        ["0.48x book", "No debt", "4.02x volume", "KOSPI 016580"],
    )
    make_post_thumb(
        "geumhwa-psc-036190-breakout-net-cash",
        "Korean Stocks · Geumhwa PSC (036190)",
        ["Q3 operating profit tripled.", "Net cash: 60% of market cap."],
        ["0.52x book", "4.56% yield", "2.9x volume", "KOSDAQ 036190"],
    )
    print("wrote og-cover.png and post thumbnails")


if __name__ == "__main__":
    main()
