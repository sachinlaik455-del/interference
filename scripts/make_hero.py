"""Generate the landing-page hero strip from a real engine run.

Three panels from actual data: original | protected (balanced profile) | amplified
per-pixel change (|delta| x 16, amplified so the bounded perturbation is visible).
This is honest product material — no stock imagery, no invented results.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from interference.engine.encoder_attack import protect_image  # noqa: E402
from interference.engine.models import registry  # noqa: E402
from interference.engine.profiles import PROFILES  # noqa: E402

PANEL_H = 340
GAP = 24
LABEL_H = 44


def main() -> None:
    original = Image.open(ROOT / "evaluation/test_images/test_01.png").convert("RGB")
    if max(original.size) > 512:
        original = original.resize((512, 512), Image.LANCZOS)
    protected, _stats = protect_image(
        original, registry.vae(), PROFILES["balanced"], seed=1234,
        device=registry.device, cancel_check=lambda: False,
    )

    a = np.asarray(original, dtype=np.int16)
    b = np.asarray(protected, dtype=np.int16)
    delta = np.abs(a - b).max(axis=2)  # per-pixel max channel change
    amp = np.clip(delta * 16, 0, 255).astype(np.uint8)
    delta_vis = Image.fromarray(255 - amp, mode="L").convert("RGB")  # dark = larger change

    panels = [
        ("Original", original),
        ("Protected (no visible change)", protected),
        ("Amplified difference (x16)", delta_vis),
    ]
    pw = PANEL_H  # square panels
    width = len(panels) * pw + (len(panels) - 1) * GAP
    height = PANEL_H + LABEL_H
    sheet = Image.new("RGB", (width, height), (247, 247, 246))
    draw = ImageDraw.Draw(sheet)
    for i, (label, im) in enumerate(panels):
        x = i * (pw + GAP)
        sheet.paste(im.resize((pw, PANEL_H), Image.LANCZOS), (x, 0))
        draw.text((x + 8, PANEL_H + 12), label, fill=(26, 28, 30))

    out = ROOT / "frontend/public/hero.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, format="PNG", optimize=True)
    print(f"wrote {out} ({sheet.size[0]}x{sheet.size[1]})")


if __name__ == "__main__":
    main()
