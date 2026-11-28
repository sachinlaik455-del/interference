"""Reduced-budget diffusion-attack validation: protect at 256, measure edit disruption."""
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from interference.engine import diffusion_attack
from interference.engine.metrics import compute_quality_metrics, perceptual_distance
from interference.engine.models import registry
from interference.engine.profiles import DIFFUSION_PROFILE

original = Image.open("evaluation/test_images_audit/portrait_512.png").convert("RGB")
pipe = registry.pipeline("img2img")
pipe.unet.enable_gradient_checkpointing()
profile = replace(DIFFUSION_PROFILE, attack_res=256, iters=30)
t0 = time.monotonic()
protected, stats = diffusion_attack.protect_image(
    original, pipe, profile, seed=777, device=registry.device, cancel_check=lambda: False,
)
print(f"diffusion protect (30 iters): {time.monotonic() - t0:.0f}s, "
      f"max_delta={stats['max_delta_8bit']}/255, loss={stats['final_loss']:.1f}", flush=True)


def edit(image):
    g = torch.Generator(device=pipe.device).manual_seed(20260101)
    return pipe(
        prompt="make it a snowy winter scene", image=image, strength=0.55,
        num_inference_steps=30, guidance_scale=7.0, generator=g,
    ).images[0]


E = Path("evaluation/results/audit/edits")
edit_orig = Image.open(E / "portrait_512_balanced_edit_original.png").convert("RGB")
edit_diff = edit(protected)
lpips_fn = registry.lpips_fn()
div = perceptual_distance(
    np.asarray(edit_orig, np.uint8), np.asarray(edit_diff, np.uint8), lpips_fn, registry.device
)
q = compute_quality_metrics(
    np.asarray(original, np.uint8), np.asarray(protected, np.uint8), lpips_fn, registry.device
)
edit_diff.save(E / "portrait_512_diffusion_edit_protected.png")
print(f"DIFFUSION edit divergence: {div} (encoder 0.6399 | noise 0.2443)")
print(f"quality: psnr={q['psnr']} ssim={q['ssim']} max_delta={q['max_delta_8bit']}/255 "
      f"mean={q['mean_delta_8bit']}")
