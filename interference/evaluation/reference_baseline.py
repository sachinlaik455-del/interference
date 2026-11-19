"""Reference-baseline parity harness: verbatim reference PGD vs our engine.

`reference_pgd` below is a direct transcription of the pgd() function in
MadryLab/photoguard, notebooks/demo_simple_attack_img2img.ipynb (MIT license,
commit 686bea75c786cb46c88fc396a0cd0ee3d7d28c2e), with two mechanical
adaptations, each marked `# [parity-harness]`:
  1. an optional explicit init tensor so both implementations start from the
     identical perturbation (the notebook initializes from the global RNG);
  2. an optional cancel_check/progress hook tuple, unused by default.
The objective, step-size decay, projection order, clamping, and fp16 autocast
are unchanged. Same-image, same-model runs of both implementations are
compared in run_parity().

Usage: python -m interference.evaluation.reference_baseline --image <path> [--iters 250]
"""
import argparse
import json
from datetime import UTC, datetime

import numpy as np
import torch
from PIL import Image

from ..engine.encoder_attack import protect_image
from ..engine.metrics import compute_quality_metrics
from ..engine.models import registry
from ..engine.profiles import PROFILES
from ..server.config import settings


def reference_preprocess(image: Image.Image) -> torch.Tensor:
    """Verbatim from MadryLab/photoguard notebooks/utils.py preprocess() (MIT)."""
    w, h = image.size
    w, h = map(lambda x: x - x % 32, (w, h))  # resize to integer multiple of 32
    image = image.resize((w, h), resample=Image.LANCZOS)
    image = np.array(image).astype(np.float32) / 255.0
    image = image[None].transpose(0, 3, 1, 2)
    image = torch.from_numpy(image)
    return 2.0 * image - 1.0


def reference_pgd(
    X,
    model,
    eps=0.1,
    step_size=0.015,
    iters=40,
    clamp_min=0,
    clamp_max=1,
    mask=None,
    init=None,  # [parity-harness] explicit init for identical starting points
):
    """Verbatim transcription of pgd() from MadryLab/photoguard
    notebooks/demo_simple_attack_img2img.ipynb (MIT, commit 686bea7).
    Only the optional `init` parameter was added (see module docstring)."""
    if init is not None:  # [parity-harness]
        X_adv = init.clone().detach()
    else:
        X_adv = X.clone().detach() + (torch.rand(X.shape) * 2 * eps - eps).cuda()
    for i in range(iters):
        actual_step_size = step_size - (step_size - step_size / 100) / iters * i

        X_adv.requires_grad_(True)

        loss = (model(X_adv).latent_dist.mean).norm()

        grad, = torch.autograd.grad(loss, [X_adv])

        X_adv = X_adv - grad.detach().sign() * actual_step_size
        X_adv = torch.minimum(torch.maximum(X_adv, X - eps), X + eps)
        X_adv.data = torch.clamp(X_adv, min=clamp_min, max=clamp_max)
        X_adv.grad = None

        if mask is not None:
            X_adv.data *= mask

    return X_adv


def run_parity(image_path: str, iters: int, seed: int) -> dict:

    dev = torch.device(registry.device)
    vae = registry.vae()
    original = Image.open(image_path).convert("RGB")
    if original.size != (512, 512):
        original = original.resize((512, 512), Image.LANCZOS)

    # Identical starting perturbation for both implementations, in fp32 like the
    # reference (half image + fp32 uniform noise promotes to fp32 there).
    g = torch.Generator(device=dev)
    g.manual_seed(seed)
    x0 = reference_preprocess(original).to(device=dev, dtype=torch.float16)
    init = x0.float() + (torch.rand(x0.shape, generator=g, device=dev) * 2 * 0.06 - 0.06)

    profile = PROFILES["balanced" if iters == 250 else "strong"]
    eps, step_size = profile.eps, profile.step_size
    assert profile.iters == iters

    # 1. Reference implementation.
    with torch.autocast("cuda"):
        adv_ref = reference_pgd(
            x0, vae.encode, eps=eps, step_size=step_size, iters=iters,
            clamp_min=-1, clamp_max=1, init=init,
        )
    ref_arr = ((adv_ref.detach() / 2 + 0.5).clamp(0, 1).squeeze(0).permute(1, 2, 0).float().cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)

    # 2. Our engine (same VAE object, same config; seed draws the same init tensor).
    def _progress(fraction: float) -> None:
        print(f"   ours: {fraction:.0%}", flush=True)

    ours_img, stats = protect_image(
        original, vae, profile, seed, device=registry.device, cancel_check=lambda: False,
        progress_cb=_progress,
    )
    ours_arr = np.asarray(ours_img, dtype=np.uint8)

    orig_arr = np.asarray(original, dtype=np.uint8)
    quality_ref = compute_quality_metrics(orig_arr, ref_arr, None)
    quality_ours = compute_quality_metrics(orig_arr, ours_arr, None)

    delta_between = np.abs(ref_arr.astype(np.int16) - ours_arr.astype(np.int16))

    def _latent_norm(arr_u8):
        x = torch.from_numpy(arr_u8.astype(np.float32) / 127.5 - 1.0)
        x = x.permute(2, 0, 1).unsqueeze(0).to(dev, dtype=torch.float16)
        with torch.no_grad(), torch.autocast("cuda"):
            return float(vae.encode(x).latent_dist.mean.norm())

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "model_id": settings.sd_model_id,
        "image": image_path,
        "iters": iters,
        "seed": seed,
        "init": "identical explicit tensor (seeded uniform in [-eps, eps])",
        "reference": {
            "source": "MadryLab/photoguard@686bea7 demo_simple_attack_img2img.ipynb pgd() (MIT)",
            "max_delta_8bit": int(np.abs(ref_arr.astype(np.int16) - orig_arr.astype(np.int16)).max()),
            "mean_delta_8bit": round(float(np.abs(ref_arr.astype(np.int16) - orig_arr.astype(np.int16)).mean()), 4),
            "psnr": quality_ref["psnr"],
            "ssim": quality_ref["ssim"],
            "latent_norm_after": round(_latent_norm(ref_arr), 4),
        },
        "ours": {
            "source": "interference/engine/encoder_attack.py protect_image()",
            "max_delta_8bit": int(np.abs(ours_arr.astype(np.int16) - orig_arr.astype(np.int16)).max()),
            "mean_delta_8bit": round(float(np.abs(ours_arr.astype(np.int16) - orig_arr.astype(np.int16)).mean()), 4),
            "psnr": quality_ours["psnr"],
            "ssim": quality_ours["ssim"],
            "latent_norm_after": round(_latent_norm(ours_arr), 4),
            "engine_stats": stats,
        },
        "pixel_difference_between_outputs": {
            "max": int(delta_between.max()),
            "mean": round(float(delta_between.mean()), 4),
        },
        "note": "Trajectories run under fp16 autocast on consumer hardware; small numerical "
                "differences are expected. The comparison validates the objective, update rule, "
                "projection, and bound behavior, not bit-identity.",
    }
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--iters", type=int, default=250, choices=[250, 1000])
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--out", default="evaluation/results/parity_reference_vs_ours.json")
    args = ap.parse_args()

    result = run_parity(args.image, args.iters, args.seed)
    from pathlib import Path

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
