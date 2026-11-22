"""Inpainting audit: does protection also degrade region-replacement edits?

The product claims disruption of AI editing generally, including inpainting. Uses the
SD 1.5 inpainting pipeline: mask the center region, ask for an object; compare the
result from the original vs the protected image (same prompt + seed).
"""
import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from ..engine.encoder_attack import protect_image
from ..engine.metrics import perceptual_distance
from ..engine.models import registry
from ..engine.profiles import PROFILES

PROMPT = "a red sports car"
MASK_FRACTION = (0.30, 0.35, 0.70, 0.65)  # l, t, r, b as fractions
STEPS = 30
GUIDANCE = 7.5
STRENGTH = 1.0
SEED = 777


def center_mask(w: int, h: int) -> Image.Image:
    m = np.zeros((h, w), dtype=np.uint8)
    left, top, right, bottom = MASK_FRACTION
    m[int(h * top): int(h * bottom), int(w * left): int(w * right)] = 255
    return Image.fromarray(m, mode="L")


def run_inpaint(pipe, img: Image.Image, mask: Image.Image) -> Image.Image:
    g = torch.Generator(device=pipe.device).manual_seed(SEED)
    return pipe(
        prompt=PROMPT,
        image=img.resize((512, 512), Image.LANCZOS),
        mask_image=mask.resize((512, 512), Image.NEAREST),
        num_inference_steps=STEPS,
        guidance_scale=GUIDANCE,
        generator=g,
    ).images[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="evaluation/test_images_audit/portrait_512.png")
    ap.add_argument("--profile", default="balanced")
    ap.add_argument("--out", default="evaluation/results/audit")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    edits = out_dir / "edits"
    edits.mkdir(parents=True, exist_ok=True)

    original = Image.open(args.image).convert("RGB")
    if max(original.size) > 512:
        original = original.resize((512, 512), Image.LANCZOS)

    profile = PROFILES[args.profile]
    protected, stats = protect_image(
        original, registry.vae(), profile, seed=424242, device=registry.device,
        cancel_check=lambda: False,
    )
    registry.unload_pipeline()

    from diffusers import StableDiffusionInpaintPipeline

    pipe = StableDiffusionInpaintPipeline.from_pretrained(
        "stable-diffusion-v1-5/stable-diffusion-inpainting", variant="fp16",
        torch_dtype=torch.float16 if registry.device == "cuda" else torch.float32,
    ).to(registry.device)
    pipe.set_progress_bar_config(disable=True)

    mask = center_mask(512, 512)
    lpips_fn = registry.lpips_fn()

    inp_orig = run_inpaint(pipe, original, mask)
    inp_prot = run_inpaint(pipe, protected, mask)

    inp_orig.save(edits / f"inpaint_{Path(args.image).stem}_{args.profile}_original.png")
    inp_prot.save(edits / f"inpaint_{Path(args.image).stem}_{args.profile}_protected.png")

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "pipeline": "stable-diffusion-v1-5/stable-diffusion-inpainting",
        "prompt": PROMPT,
        "steps": STEPS,
        "guidance": GUIDANCE,
        "seed": SEED,
        "mask_fraction": MASK_FRACTION,
        "profile": args.profile,
        "inpaint_divergence_lpips": perceptual_distance(
            np.asarray(inp_orig, dtype=np.uint8), np.asarray(inp_prot, dtype=np.uint8), lpips_fn, registry.device
        ),
        "clip_cosine_original": __import__("interference.evaluation.run_audit", fromlist=["clip_cosine"]).clip_cosine(inp_orig, PROMPT),
        "clip_cosine_protected": __import__("interference.evaluation.run_audit", fromlist=["clip_cosine"]).clip_cosine(inp_prot, PROMPT),
        "protect_stats": stats,
    }
    (out_dir / f"inpaint_{Path(args.image).stem}_{args.profile}.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
