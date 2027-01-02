"""Character chart thumbnail (1200x630) for the top of a post. Settings: scripts/heroes.json
usage: python scripts/gen_hero.py [slug ...]   (Windows: uses Segoe UI)
"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
INK, GREY, BLUE, RED = "#1d1a17", "#6b665e", "#2b62c4", "#d8332f"
YEL, BOX, SHADOW = "#fbc52d", "#ffe98f", "#ddd6c4"
AX, TOP, BOT, RIGHT = 319, 130, 572, 1168


def font(size, bold=True):
    return ImageFont.truetype("C:/Windows/Fonts/" + ("segoeuib.ttf" if bold else "segoeui.ttf"), size)


def pill(d, x, cy, text, fill, ink, size=28, anchor="l"):
    f = font(size); w = d.textlength(text, font=f) + 34; h = size + 18
    x0 = x if anchor == "l" else x - w
    d.rounded_rectangle((x0 + 4, cy - h / 2 + 5, x0 + w + 4, cy + h / 2 + 5), 15, fill=SHADOW)
    d.rounded_rectangle((x0, cy - h / 2, x0 + w, cy + h / 2), 15, fill=fill, outline=INK, width=4)
    d.text((x0 + w / 2, cy - 2), text, font=f, fill=ink, anchor="mm")


def dashed(d, y, color, width, x1=RIGHT):
    for x in range(AX, x1, 40):
        d.line((x, y, min(x + 24, x1), y), fill=color, width=width)


def draw(c, out):
    im = Image.open(ROOT / "scripts/hero-base.png").convert("RGB"); d = ImageDraw.Draw(im)
    cur, dec = c["currency"], c.get("decimals", 0)
    m = lambda v: f"{cur}{v:,.{dec}f}"
    vals = [c[k] for k in ("price", "breakout", "lo", "hi", "stop")]
    span = max(vals) - min(vals)
    step = next(s * 10 ** e for e in range(-2, 7) for s in (1, 2, 5) if span / (s * 10 ** e) <= 6)
    lo, hi = min(vals) - span * .10, max(vals) + span * .13
    y = lambda v: BOT - (v - lo) / (hi - lo) * (BOT - TOP)
    tick = lambda v: f"{v / 1e6:.2f}M" if hi >= 1e6 else f"{v:,.{0 if step >= 1 else 2}f}"
    pill(d, 22, 32, c["badge"], YEL, INK, 25)
    d.text((228, 87), f'{c["name"]} ({c["code"]})', font=font(42), fill=INK, anchor="lm")
    d.text((1178, 88), c["fact"], font=font(28), fill=c.get("fact_color", RED), anchor="rm")
    d.text((1178, 33), "MoneyCal", font=font(26, False), fill=GREY, anchor="rm")
    d.line((AX, TOP - 6, AX, BOT + 6), fill=INK, width=4)
    t = -(-lo // step) * step
    while t <= hi:
        d.line((AX - 13, y(t), AX, y(t)), fill=INK, width=4)
        d.text((AX - 19, y(t) - 1), tick(t), font=font(25, False), fill=GREY, anchor="rm"); t += step
    a, b, by, py = y(c["hi"]), y(c["lo"]), y(c["breakout"]), y(c["price"])
    h, inside = b - a, c["lo"] <= c["price"] <= c["hi"]
    if h < 64:
        raise SystemExit(f'{c["name"]}: zone box too thin ({h:.0f}px)')
    d.rounded_rectangle((358, a + 5, RIGHT + 5, b + 6), 16, fill=SHADOW)
    d.rounded_rectangle((353, a, RIGHT, b), 16, fill=BOX, outline=INK, width=5)
    rng = f'{m(c["lo"])} – {m(c["hi"])}'
    if h < 125:  # thin box: label and range on one line
        z, f1, f2 = c["zone"] + "  ", font(32), font(46)
        x = 760 - (d.textlength(z, font=f1) + d.textlength(rng, font=f2)) / 2
        d.text((x, (a + b) / 2 - 2), z, font=f1, fill=INK, anchor="lm")
        d.text((x + d.textlength(z, font=f1), (a + b) / 2 - 3), rng, font=f2, fill=BLUE, anchor="lm")
    else:  # keep the text on the side of the box away from the price tag
        low = inside and py > (a + b) / 2
        p1, p2 = (.18, .46) if low else (.54, .82) if inside else (.30, .68)
        d.text((760, a + h * p1), c["zone"], font=font(int(min(36, h * .24))), fill=INK, anchor="mm")
        d.text((760, a + h * p2), rng, font=font(int(min(54, h * .36))), fill=BLUE, anchor="mm")
    dashed(d, by, "#857d70", 5)
    d.text((AX + 14, by - 24 if (py - by > 40 or by - py > 74 or (inside and py > by)) else by + 24), f'{c["bword"]} {m(c["breakout"])}', font=font(27), fill=GREY, anchor="lm")
    dashed(d, y(c["stop"]), RED, 7, 940)
    pill(d, RIGHT, y(c["stop"]), f'{c["sword"]} {m(c["stop"])}', RED, "white", 27, "r")
    ptxt = f'{c["day"]} {m(c["price"])}'
    if inside:
        d.line((AX, py, RIGHT, py), fill=INK, width=4)
        pill(d, RIGHT - 22, py, ptxt, "#2f2a25", "white", 29, "r")
    else:
        gap = (c["price"] / c["hi"] - 1) if c["price"] > c["hi"] else (c["price"] / c["lo"] - 1)
        d.line((AX, py, RIGHT, py), fill=INK, width=4)
        pill(d, AX + 12, py - 26, ptxt, "#2f2a25", "white", 28)
        pill(d, RIGHT, py - 26, f'{abs(gap) * 100:.1f}% {"above" if gap > 0 else "below"} zone', YEL, INK, 26, "r")
    d.text((AX + 14, 608), c["note"] + " · Not financial advice", font=font(20, False), fill=GREY, anchor="lm")
    im.save(out, optimize=True); print(out.name)


if __name__ == "__main__":
    for k, c in json.loads((ROOT / "scripts/heroes.json").read_text(encoding="utf8")).items():
        if len(sys.argv) < 2 or k in sys.argv[1:]:
            draw(c, ROOT / f"static/img/thumbs/{k}.png")
