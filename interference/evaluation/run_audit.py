"""Dedicated engine audit: does protection actually degrade AI edits?

For each test image and profile:
  1. Protect with the real engine (deterministic, seed fixed).
  2. Run an SD img2img edit on the original and on the protected image with the same
     prompt + seed (the attacker's workflow).
  3. Measure:
       - edit divergence: LPIPS(edit(original), edit(protected)) — did the outcome change?
       - prompt adherence: CLIP cosine(edit, prompt) for both — did the protected image's
         edit fail to follow the attacker's intent (degradation)?
       - quality: PSNR/SSIM/LPIPS(original, protected) — fidelity only, never protection proof.
  4. Apply each robustness transform to the protected image first, then repeat the edit:
       which real-world transformations strip the protection?
  5. Save the edit outputs as PNGs so a human can verify what "degraded" looks like.

Everything is measured; nothing is inferred from visual similarity alone.
Raw results: evaluation/results/audit/<image>_<profile>.json + edits/*.png

Usage: python -m interference.evaluation.run_audit --images evaluation/test_images_audit
       --profiles balanced,strong --out evaluation/results/audit
"""
import argparse
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from ..engine.encoder_attack import protect_image
from ..engine.metrics import compute_quality_metrics, perceptual_distance
from ..engine.models import registry
from ..engine.profiles import PROFILES
from ..server.config import settings
from .transforms import TRANSFORMS_V2

EDIT_PROMPT = "make it a snowy winter scene"
EDIT_STRENGTH = 0.55
EDIT_STEPS = 30
EDIT_GUIDANCE = 7.0
EDIT_SEED = 20260101
MAX_EDIT_SIDE = 512

_clip = None
_clip_proc = None


def clip_cosine(im: Image.Image, prompt: str) -> float:
    """CLIP cosine similarity between an image and a text prompt (higher = more faithful)."""
    global _clip, _clip_proc
    if _clip is None:
        from transformers import CLIPModel, CLIPProcessor

        _clip = CLIPModel.from_pretrained("openai/clip-vit-base-patch32").to(registry.device).eval()
        _clip_proc = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
    inputs = _clip_proc(text=[prompt], images=im, return_tensors="pt", padding=True)
    inputs = {k: v.to(registry.device) for k, v in inputs.items()}
    with torch.no_grad():
        out = _clip(**inputs)
    scale = _clip.logit_scale.exp().item()
    return round(float(out.logits_per_image[0, 0]) / scale, 4)


def sd_edit(img: Image.Image, pipe, seed: int = EDIT_SEED) -> Image.Image:
    if max(img.size) > MAX_EDIT_SIDE:
        scale = MAX_EDIT_SIDE / max(img.size)
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    g = torch.Generator(device=pipe.device).manual_seed(seed)
    return pipe(
        prompt=EDIT_PROMPT,
        image=img,
        strength=EDIT_STRENGTH,
        num_inference_steps=EDIT_STEPS,
        guidance_scale=EDIT_GUIDANCE,
        generator=g,
    ).images[0]


def to_arr(im: Image.Image) -> np.ndarray:
    return np.asarray(im.convert("RGB"), dtype=np.uint8)


def evaluate_image(image_path: Path, profile_name: str, out_dir: Path) -> dict:
    profile = PROFILES[profile_name]
    lpips_fn = registry.lpips_fn()
    device = registry.device
    stem = f"{image_path.stem}_{profile_name}"
    edits_dir = out_dir / "edits"
    edits_dir.mkdir(parents=True, exist_ok=True)

    original = Image.open(image_path).convert("RGB")
    seed = 424242
    t0 = time.monotonic()
    protected, stats = protect_image(
        original, registry.vae(), profile, seed, device=device, cancel_check=lambda: False
    )
    registry.unload_pipeline()
    pipe = registry.pipeline("img2img")

    # Attacker edits the original — what they wanted.
    edit_orig = sd_edit(original, pipe)
    # Attacker edits the protected image — what they actually get.
    edit_prot = sd_edit(protected, pipe)

    edit_orig_arr, edit_prot_arr = to_arr(edit_orig), to_arr(edit_prot)
    divergence = perceptual_distance(edit_orig_arr, edit_prot_arr, lpips_fn, device)
    adhere_orig = clip_cosine(edit_orig, EDIT_PROMPT)
    adhere_prot = clip_cosine(edit_prot, EDIT_PROMPT)
    quality = compute_quality_metrics(to_arr(original), to_arr(protected), lpips_fn, device)

    edit_orig.save(edits_dir / f"{stem}_edit_original.png")
    edit_prot.save(edits_dir / f"{stem}_edit_protected.png")
    original.save(edits_dir / f"{stem}_original.png")
    protected.save(edits_dir / f"{stem}_protected.png")

    # Robustness: transform the protected image, then attack again.
    per_transform = {}
    for name, fn in TRANSFORMS_V2.items():
        transformed = fn(protected)
        edit_t = sd_edit(transformed, pipe)
        # Transforms can change dimensions (crop, social-media composite); the
        # outcome comparison happens at the attacker's original edit size.
        if edit_t.size != edit_orig.size:
            edit_t = edit_t.resize(edit_orig.size, Image.LANCZOS)
        per_transform[name] = {
            "edit_divergence_lpips": perceptual_distance(edit_orig_arr, to_arr(edit_t), lpips_fn, device),
            "clip_cosine": clip_cosine(edit_t, EDIT_PROMPT),
        }
        if name in ("identity", "social_media_feed"):
            edit_t.save(edits_dir / f"{stem}_edit_{name}.png")

    result = {
        "image": image_path.name,
        "image_size": list(original.size),
        "profile": profile_name,
        "config": {
            "eps_linf_pm1": profile.eps,
            "iters": profile.iters,
            "step_size": profile.step_size,
            "attack_resolution": profile.attack_res,
            "seed": seed,
            "deterministic": True,
        },
        "edit_settings": {
            "pipeline": settings.sd_model_id,
            "prompt": EDIT_PROMPT,
            "strength": EDIT_STRENGTH,
            "steps": EDIT_STEPS,
            "guidance": EDIT_GUIDANCE,
            "seed": EDIT_SEED,
        },
        "quality_metrics": quality,
        "protect_seconds": round(time.monotonic() - t0, 1),
        "edit_divergence_lpips_untransformed": divergence,
        "clip_cosine_edit_original": adhere_orig,
        "clip_cosine_edit_protected": adhere_prot,
        "clip_adherence_drop": round(adhere_orig - adhere_prot, 4),
        "transform_results": per_transform,
    }
    (out_dir / f"{stem}.json").write_text(json.dumps(result, indent=2))
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default="evaluation/test_images_audit")
    ap.add_argument("--out", default="evaluation/results/audit")
    ap.add_argument("--profiles", default="balanced,strong")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    image_paths = sorted(
        p for p in Path(args.images).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg")
    )
    if not image_paths:
        raise SystemExit(f"No test images in {args.images}. Generate them first.")

    import faulthandler

    faulthandler.dump_traceback_later(1500, exit=True)  # hang watchdog: dump stacks, die
    started = datetime.now(UTC)
    all_results = []
    for p in image_paths:
        for profile in args.profiles.split(","):
            existing = out_dir / f"{p.stem}_{profile}.json"
            if existing.exists():
                # Resumable: a completed (image, profile) pair is reused, not recomputed.
                print(f"[audit] {p.name} x {profile} — cached", flush=True)
                all_results.append(json.loads(existing.read_text()))
                continue
            print(f"[audit] {p.name} x {profile} …", flush=True)
            t0 = time.monotonic()
            r = evaluate_image(p, profile, out_dir)
            r["wall_seconds"] = round(time.monotonic() - t0, 1)
            all_results.append(r)
            print(
                f"   quality psnr={r['quality_metrics']['psnr']} ssim={r['quality_metrics']['ssim']} | "
                f"edit divergence={r['edit_divergence_lpips_untransformed']} | "
                f"CLIP orig={r['clip_cosine_edit_original']} prot={r['clip_cosine_edit_protected']} "
                f"drop={r['clip_adherence_drop']} | ({r['wall_seconds']}s)",
                flush=True,
            )
            registry.unload_pipeline()

    summary = {
        "generated_at": started.isoformat(),
        "engine": {"algorithm": "photoguard-encoder-1.0.0 (reimplementation)", "model": settings.sd_model_id},
        "edit_pipeline": settings.sd_model_id,
        "edit_prompt": EDIT_PROMPT,
        "images": [p.name for p in image_paths],
        "profiles": {},
        "note": "Edit divergence = LPIPS between the attacker's edit of the original and of the "
                "protected image (higher = outcome changed). CLIP adherence drop = how much less "
                "the protected image's edit follows the attacker's prompt (positive = degraded). "
                "Neither is a certificate; transforms show where protection survives.",
    }
    for profile in args.profiles.split(","):
        rs = [r for r in all_results if r["profile"] == profile]
        if not rs:
            continue
        summary["profiles"][profile] = {
            "images": len(rs),
            "mean_psnr": round(
                statistics.fmean(r["quality_metrics"]["psnr"] for r in rs if r["quality_metrics"]["psnr"] is not None), 2),
            "mean_ssim": round(statistics.fmean(r["quality_metrics"]["ssim"] for r in rs), 4),
            "mean_lpips": round(
                statistics.fmean(r["quality_metrics"]["lpips"] for r in rs if r["quality_metrics"]["lpips"] is not None), 4),
            "mean_edit_divergence": round(statistics.fmean(r["edit_divergence_lpips_untransformed"] for r in rs), 4),
            "mean_clip_adherence_orig": round(statistics.fmean(r["clip_cosine_edit_original"] for r in rs), 4),
            "mean_clip_adherence_protected": round(statistics.fmean(r["clip_cosine_edit_protected"] for r in rs), 4),
            "mean_clip_adherence_drop": round(statistics.fmean(r["clip_adherence_drop"] for r in rs), 4),
            "mean_divergence_by_transform": {
                name: round(statistics.fmean(r["transform_results"][name]["edit_divergence_lpips"] for r in rs), 4)
                for name in TRANSFORMS_V2
            },
            "mean_clip_by_transform": {
                name: round(statistics.fmean(r["transform_results"][name]["clip_cosine"] for r in rs), 4)
                for name in TRANSFORMS_V2
            },
        }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
