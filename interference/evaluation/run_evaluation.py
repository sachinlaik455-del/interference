"""Protection evaluation harness.

Measures, per test image and profile:
  1. Quality: PSNR/SSIM/LPIPS between original and protected image.
  2. Edit disruption: run an SD img2img edit (same prompt+seed) on the original and on the
     protected image; measure how different the two edit outputs are (LPIPS divergence) and
     how much the protected image's edit degrades relative to the original's edit.
  3. Robustness: repeat the edit-divergence measurement after each robustness transform is
     applied to the protected image first (resize, JPEG, blur, denoise, noisy upscaling).

This is a model-based evaluation on the deployment's own surrogate model. It does not
certify protection against any other attacker setup; limits are documented in
docs/evaluation.md.

Usage: python -m interference.evaluation.run_evaluation --out evaluation/results
"""
import argparse
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from ..engine.encoder_attack import protect_image
from ..engine.metrics import compute_quality_metrics, perceptual_distance
from ..engine.models import registry
from ..engine.profiles import PROFILES
from ..server.config import settings
from .transforms import TRANSFORMS

EDIT_PROMPT = "a professional portrait photograph, studio lighting"
EDIT_STRENGTH = 0.55
EDIT_STEPS = 30
EDIT_GUIDANCE = 7.0
EDIT_SEED = 20260101


def sd_edit(img: Image.Image, pipe, seed: int = EDIT_SEED) -> Image.Image:
    g = torch.Generator(device=pipe.device).manual_seed(seed)
    out = pipe(
        prompt=EDIT_PROMPT,
        image=img,
        strength=EDIT_STRENGTH,
        num_inference_steps=EDIT_STEPS,
        guidance_scale=EDIT_GUIDANCE,
        generator=g,
    ).images[0]
    return out


def to_array(im: Image.Image) -> np.ndarray:
    return np.asarray(im.convert("RGB"), dtype=np.uint8)


def evaluate_image(image_path: Path, profile_name: str, out_dir: Path, sizes: int = 6) -> dict:
    profile = PROFILES[profile_name]
    pipe = registry.pipeline()
    lpips_fn = registry.lpips_fn()
    device = registry.device

    original = Image.open(image_path).convert("RGB")
    # The evaluation deployment has 6GB VRAM; run the edit at a resolution the pipeline handles.
    max_edit = 512
    if max(original.size) > max_edit:
        original = original.resize(
            (original.width * max_edit // max(original.size), original.height * max_edit // max(original.size)),
            Image.LANCZOS,
        )

    seed = 424242
    protected, stats = protect_image(
        original, registry.vae(), profile, seed, device=device,
        cancel_check=lambda: False,
    )
    registry.unload_pipeline()  # free encoder-attack memory before the edit pipeline reloads
    pipe = registry.pipeline()

    edit_orig = to_array(sd_edit(original, pipe))
    edit_prot = to_array(sd_edit(protected, pipe))

    divergence = perceptual_distance(edit_orig, edit_prot, lpips_fn, device)
    quality = compute_quality_metrics(to_array(original), to_array(protected), lpips_fn, device)

    per_transform = {}
    for name, fn in TRANSFORMS.items():
        t0 = time.monotonic()
        transformed = fn(protected)
        edit_t = to_array(sd_edit(transformed, pipe))
        per_transform[name] = {
            "edit_divergence_lpips": perceptual_distance(edit_orig, edit_t, lpips_fn, device),
            "seconds": round(time.monotonic() - t0, 1),
        }

    result = {
        "image": image_path.name,
        "profile": profile_name,
        "dimensions": list(original.size),
        "quality_metrics": quality,
        "attack_stats": stats,
        "edit_settings": {
            "prompt": EDIT_PROMPT,
            "strength": EDIT_STRENGTH,
            "steps": EDIT_STEPS,
            "guidance": EDIT_GUIDANCE,
            "seed": EDIT_SEED,
            "model": settings.sd_model_id,
        },
        "edit_divergence_lpips_untransformed": divergence,
        "transform_results": per_transform,
    }
    out_path = out_dir / f"{image_path.stem}_{profile_name}.json"
    out_path.write_text(json.dumps(result, indent=2))
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default="evaluation/test_images", help="directory of test images")
    ap.add_argument("--out", default="evaluation/results")
    ap.add_argument("--profiles", default="balanced,strong,research")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    image_paths = sorted(
        p for p in Path(args.images).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg")
    )
    if not image_paths:
        raise SystemExit(f"No test images in {args.images}. Run scripts/make_test_images.py first.")

    started = datetime.now(timezone.utc)
    all_results = []
    for p in image_paths:
        for profile in args.profiles.split(","):
            print(f"[eval] {p.name} x {profile} …", flush=True)
            t0 = time.monotonic()
            r = evaluate_image(p, profile, out_dir)
            r["wall_seconds"] = round(time.monotonic() - t0, 1)
            all_results.append(r)
            print(
                f"   psnr={r['quality_metrics']['psnr']} "
                f"divergence={r['edit_divergence_lpips_untransformed']} "
                f"({r['wall_seconds']}s)",
                flush=True,
            )
            registry.unload_pipeline()

    # Aggregate summary.
    summary = {"generated_at": started.isoformat(), "model": settings.sd_model_id, "images": len(image_paths), "profiles": {}}
    for profile in args.profiles.split(","):
        rs = [r for r in all_results if r["profile"] == profile]
        if not rs:
            continue
        summary["profiles"][profile] = {
            "mean_psnr": round(
                statistics.fmean(r["quality_metrics"]["psnr"] for r in rs if r["quality_metrics"]["psnr"] is not None), 2
            ),
            "mean_ssim": round(statistics.fmean(r["quality_metrics"]["ssim"] for r in rs), 4),
            "mean_edit_divergence_lpips": round(
                statistics.fmean(r["edit_divergence_lpips_untransformed"] for r in rs), 4
            ),
            "mean_divergence_by_transform": {
                name: round(statistics.fmean(r["transform_results"][name]["edit_divergence_lpips"] for r in rs), 4)
                for name in TRANSFORMS
            },
        }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary["profiles"], indent=2))


if __name__ == "__main__":
    main()
