"""Performance benchmark: real timings and memory on the deployment hardware.

Measures model cold-start, warm per-image protection latency by profile and image
size, and peak GPU memory. No synthetic numbers; every value comes from an actual run.

Usage: python -m interference.evaluation.benchmark --out evaluation/results/performance.json
"""
import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from ..engine.encoder_attack import protect_image
from ..engine.models import device_info, registry
from ..engine.profiles import PROFILES
from ..server.config import settings


def make_photo(w: int, h: int, seed: int) -> Image.Image:
    """Synthetic photographic-texture image (no network, no licensing issues)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    base = (
        128
        + 40 * np.sin(xx / 37.0)
        + 30 * np.cos(yy / 23.0)
        + rng.normal(0, 12, (h, w, 1))
    )
    arr = np.stack([base, base * 0.9 + 12, base * 0.8 - 10], axis=2).clip(0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def vram_peak_gb() -> float:
    if torch.cuda.is_available():
        return torch.cuda.max_memory_allocated() / 1e9
    return 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="evaluation/results/performance.json")
    args = ap.parse_args()

    env = {
        "cpu": platform_cpu(),
        "gpu": (torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none"),
        "vram_total_gb": round(device_info().vram_total_gb, 2) if torch.cuda.is_available() else 0,
        "torch": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "model_id": settings.sd_model_id,
    }

    # Cold start: first VAE load from disk cache.
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    t0 = time.monotonic()
    registry.vae()
    cold_load_s = round(time.monotonic() - t0, 2)

    # Warm per-image runs. Optimization cost scales with attack resolution and
    # iterations, not input size (the perturbation is computed at attack_res and
    # upsampled), so two input sizes suffice.
    runs = []
    sizes = [(512, 512), (1536, 1024)]
    for profile_name in ("balanced", "strong", "research"):
        profile = PROFILES[profile_name]
        for (w, h) in sizes:
            img = make_photo(w, h, seed=w * 7 + h)
            if torch.cuda.is_available():
                torch.cuda.reset_peak_memory_stats()
                torch.cuda.synchronize()
            t0 = time.monotonic()
            out, stats = protect_image(
                img, registry.vae(), profile, seed=42,
                device=registry.device, cancel_check=lambda: False,
            )
            if torch.cuda.is_available():
                torch.cuda.synchronize()
            elapsed = round(time.monotonic() - t0, 2)
            runs.append({
                "profile": profile_name,
                "iters": profile.iters,
                "input_wh": [w, h],
                "seconds_total": elapsed,
                "engine_seconds": stats["elapsed_seconds"],
                "seconds_per_iter": round(stats["elapsed_seconds"] / profile.iters, 3),
                "peak_vram_gb": round(vram_peak_gb(), 2),
                "max_delta_8bit": stats["max_delta_8bit"],
                "final_loss": stats["final_loss"],
            })
            print(f"{profile_name:9s} {w}x{h}: {elapsed}s ({runs[-1]['seconds_per_iter']}s/iter, "
                  f"peak vram {runs[-1]['peak_vram_gb']} GB)", flush=True)

    # Cost of reproducibility: the same balanced run with deterministic algorithms disabled.
    determinism_cost = None
    if torch.cuda.is_available():
        img = make_photo(512, 512, seed=1)
        torch.use_deterministic_algorithms(False)
        torch.backends.cudnn.deterministic = False
        torch.backends.cudnn.benchmark = True
        t0 = time.monotonic()
        _, stats_nd = protect_image(
            img, registry.vae(), PROFILES["balanced"], seed=42,
            device=registry.device, cancel_check=lambda: False, deterministic=False,
        )
        nd_total = round(time.monotonic() - t0, 2)
        determinism_cost = {
            "balanced_512_non_deterministic_seconds": nd_total,
            "balanced_512_non_deterministic_seconds_per_iter": round(
                stats_nd["elapsed_seconds"] / PROFILES["balanced"].iters, 3),
            "note": "The shipped configuration is deterministic; this run quantifies its cost.",
        }
        torch.backends.cudnn.benchmark = False
        print(f"non-deterministic balanced 512: {nd_total}s", flush=True)

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": env,
        "model_cold_load_seconds": cold_load_s,
        "runs": runs,
        "determinism_cost": determinism_cost,
        "note": "Latency is the full engine call (optimize + upsample + 8-bit convert). "
                "Queue wait and report generation are excluded by design.",
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    print(json.dumps(env, indent=2))


def platform_cpu() -> str:
    import platform

    return platform.processor() or platform.machine()


if __name__ == "__main__":
    main()
