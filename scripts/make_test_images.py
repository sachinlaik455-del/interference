"""Generate a synthetic test dataset with the deployment's own SD model.

Generated images avoid licensing issues entirely (no real person's photo, no scraped
material). Prompts produce photograph-like content typical of the product's audience.
"""
import argparse
from pathlib import Path

import torch

from interference.engine.models import registry
from interference.server.config import settings

PROMPTS = [
    "a candid photograph of a hiker on a mountain trail at sunrise, backpack, natural light",
    "a still life photograph of a wooden desk with a camera, notebook and coffee, window light",
    "a street photograph of a market stall with fruit, morning light, shallow depth of field",
    "a landscape photograph of a lake with reeds and distant hills, overcast sky",
    "an interior photograph of a reading corner with an armchair and books, warm lamp light",
    "a close-up photograph of a bicycle leaning against a brick wall, autumn leaves",
]

NEG = "text, watermark, signature, logo, frame"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="evaluation/test_images")
    ap.add_argument("--count", type=int, default=6)
    ap.add_argument("--size", type=int, default=512)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pipe = registry.pipeline()

    for i, prompt in enumerate(PROMPTS[: args.count]):
        g = torch.Generator(device=pipe.device).manual_seed(1000 + i)
        img = pipe(prompt=prompt, negative_prompt=NEG, num_inference_steps=30, guidance_scale=7.0, height=args.size, width=args.size, generator=g).images[0]
        img.save(out / f"test_{i:02d}.png")
        print(f"wrote {out / f'test_{i:02d}.png'}")


if __name__ == "__main__":
    main()
