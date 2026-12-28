"""Draw the link-preview image, site_src/og-card.png (1200 by 630), from the built site's data.

    python tools/undertow.py build && python tools/make_card.py

Run by hand when the chart should be refreshed; the image is committed, and no workflow runs this. Needs Pillow and a
TrueType font (Segoe UI, else DejaVu Sans), which nothing else in the repository does. The chart is the page's own
"Disclosures over time": one row per publisher that disclosed operations, one mark per report or month, sized by the
number of operations it lists.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site_src" / "og-card.png"
W, H, SCALE = 1200, 630, 2
ROWS = [("meta", "Meta", "#3b5bdb"), ("google", "Google", "#c2410c"), ("openai", "OpenAI", "#0f766e"),
        ("anthropic", "Anthropic", "#881337"), ("tiktok", "TikTok", "#a21caf"), ("eeas", "EEAS", "#1e40af")]
FONTS = {False: ("C:/Windows/Fonts/segoeui.ttf", "DejaVuSans.ttf"),
         True: ("C:/Windows/Fonts/segoeuib.ttf", "DejaVuSans-Bold.ttf")}


def font(size: int, bold: bool = False):
    for name in FONTS[bold]:
        try:
            return ImageFont.truetype(name, size * SCALE)
        except OSError:
            continue
    raise SystemExit("make_card needs Segoe UI or DejaVu Sans")


def marks(items: list[dict]) -> Counter:
    """(publisher, date) -> operations, on the page's own rule: Google by month, the others by report date."""
    out: Counter = Counter()
    for it in items:
        if it.get("activity") or it.get("designation") or it["publisher"] not in {r[0] for r in ROWS}:
            continue
        if it["publisher"] == "google" and it.get("period") and len(it["period"]) == 7:
            when = it["period"] + "-15"
        else:
            when = (it.get("disclosed_at") or "")[:10]
        if when:
            out[(it["publisher"], when)] += 1
    return out


def draw(page: dict) -> Image.Image:
    im = Image.new("RGB", (W * SCALE, H * SCALE), "#f5f6f4")
    d = ImageDraw.Draw(im, "RGBA")

    def text(x, y, s, f, fill="#13202b", anchor="la"):
        d.text((x * SCALE, y * SCALE), s, font=f, fill=fill, anchor=anchor)

    got = marks(page["items"])
    total = sum(got.values())
    asof = date.fromisoformat(page["generated_at"][:10])
    text(56, 34, "Undertow", font(52, True))
    text(56, 104, "Influence operations that platforms and governments have disclosed", font(29), "#56616b")
    d.rounded_rectangle([40 * SCALE, 162 * SCALE, 1160 * SCALE, 560 * SCALE], 8 * SCALE, fill="#ffffff",
                        outline="#d5d9d6", width=SCALE)
    left, right, top, step = 200, 1124, 200, 53
    t0, t1 = date(2024, 1, 1).toordinal(), asof.toordinal() + 20

    def x(when: date) -> float:
        return left + (right - left) * (when.toordinal() - t0) / (t1 - t0)

    for y in range(2024, asof.year + 1):
        gx = x(date(y, 1, 1))
        d.line([gx * SCALE, 178 * SCALE, gx * SCALE, 522 * SCALE], fill="#d5d9d6", width=SCALE)
        text(gx + 6, 526, str(y), font(20), "#56616b")
    for i, (pub, label, colour) in enumerate(ROWS):
        cy = top + step * i + 12
        d.line([left * SCALE, cy * SCALE, right * SCALE, cy * SCALE], fill="#d5d9d6", width=SCALE)
        text(62, cy, label, font(24, True), colour, "lm")
        for (p, when), n in sorted(got.items(), key=lambda kv: -kv[1]):
            if p != pub:
                continue
            r, cx = max(6.0, min(25.0, 3.6 * math.sqrt(n))), x(date.fromisoformat(when))
            d.ellipse([(cx - r) * SCALE, (cy - r) * SCALE, (cx + r) * SCALE, (cy + r) * SCALE], fill=colour + "8c",
                      outline=colour, width=2 * SCALE)
    text(56, 578, f"{total} operations, as of {asof.day} {asof:%B %Y}. Each circle is one report or month. "
                  "Google is read from 2026 on.", font(21), "#56616b")
    text(1144, 48, "The Intelligence Company", font(22), "#56616b", "ra")
    return im.resize((W, H), Image.LANCZOS)


if __name__ == "__main__":
    data = json.loads((ROOT / "site" / "data" / "snapshot.json").read_text(encoding="utf-8"))
    draw(data).save(OUT, optimize=True)
    print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size:,} bytes")
