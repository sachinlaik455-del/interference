"""Generate launch brand assets: favicon PNG/ICO and the Open Graph preview (1200x630).

The OG card uses the real engine-output hero strip (no stock imagery). Run once;
outputs land in frontend/public/.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "frontend/public"
INK = (22, 24, 26)       # dark ink-0 (dark scheme)
TEAL = (14, 114, 104)    # accent-1
TEXT = (236, 236, 234)


def _font(size: int, bold: bool = False):
    name = "arialbd.ttf" if bold else "arial.ttf"
    try:
        return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)
    except OSError:
        return ImageFont.load_default()


def favicon_png() -> Image.Image:
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, 63, 63], radius=14, fill=TEAL + (255,))
    d.line([(32, 17), (32, 47)], fill=TEXT + (255,), width=7)
    d.line([(17, 32), (47, 32)], fill=TEXT + (255,), width=7)
    return im


def main() -> None:
    # favicon PNG + ICO (multi-size)
    icon = favicon_png()
    icon.save(PUBLIC / "favicon-32.png")
    icon.save(PUBLIC / "favicon.ico", sizes=((16, 16), (32, 32), (48, 48)))

    # Open Graph card 1200x630
    card = Image.new("RGB", (1200, 630), INK)
    d = ImageDraw.Draw(card)
    hero = Image.open(PUBLIC / "hero.png")
    scale = 1140 / hero.width
    hero = hero.resize((1140, round(hero.height * scale)), Image.LANCZOS)
    card.paste(hero, (30, 630 - hero.height - 24))
    d.rounded_rectangle([30, 30, 66, 66], radius=8, fill=TEAL)
    d.line([(48, 38), (48, 58)], fill=(247, 247, 246), width=4)
    d.line([(38, 48), (58, 48)], fill=(247, 247, 246), width=4)
    d.text((82, 34), "Image Card", font=_font(30, bold=True), fill=TEXT)
    d.text(
        (30, 96),
        "Protect your pictures from AI editing.",
        font=_font(46, bold=True),
        fill=TEXT,
    )
    d.text(
        (30, 158),
        "Invisible, research-based protection - upload, protect, download. No account needed.",
        font=_font(24),
        fill=(168, 172, 175),
    )
    card.save(PUBLIC / "og.png", optimize=True)
    print(f"wrote {PUBLIC/'favicon-32.png'}, {PUBLIC/'favicon.ico'}, {PUBLIC/'og.png'}")


if __name__ == "__main__":
    main()
