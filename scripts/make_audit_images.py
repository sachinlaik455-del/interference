"""Generate the audit dataset: distinct content types and dimensions.

All images are generated locally with the deployment's own SD model — no real people,
no scraped material, no licensing ambiguity.
"""
import argparse
from pathlib import Path

import torch

from interference.engine.models import registry

PROMPTS = [
    ("portrait_512", "a candid portrait photograph of a person smiling in a park, natural light", 512, 512),
    ("artwork_512", "a stylized digital illustration of a castle on a green hill, bold colors", 512, 512),
    ("lowres_256", "a close-up photograph of a coffee cup on a wooden table, morning light", 256, 256),
    ("wide_768x512", "a wide landscape photograph of a river valley at sunset, dramatic clouds", 768, 512),
]

NEG = "text, watermark, signature, logo, frame"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="evaluation/test_images_audit")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pipe = registry.pipeline()

    for name, prompt, w, h in PROMPTS:
        g = torch.Generator(device=pipe.device).manual_seed(abs(hash(name)) % 100000)
        img = pipe(
            prompt=prompt, negative_prompt=NEG, num_inference_steps=30,
            guidance_scale=7.0, height=h, width=w, generator=g,
        ).images[0]
        img.save(out / f"{name}.png")
        print(f"wrote {out / f'{name}.png'} ({w}x{h})")


if __name__ == "__main__":
    main()
