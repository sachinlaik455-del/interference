"""PhotoGuard encoder attack ("imbuing"), reimplemented from the reference source.

Reference: MadryLab/photoguard, notebooks/demo_simple_attack_img2img.ipynb (MIT,
commit 686bea7). The reference minimizes the L2 norm of the VAE-encoder latent mean
under an L-inf pixel bound with sign-PGD; that is the paper's target-embedding attack
with target t = 0. We implement the general form ||Enc(x') - t|| with t defaulting
to zero (matching the reference demo exactly), keep the step decay, projection, and
fp16 autocast, and add: cancellation checkpoints, real progress reporting, and
perturbation upscaling back to full image resolution.

Deltas from the reference are documented in docs/protection-method.md.
"""
import time

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image


class ProtectionCancelled(Exception):
    pass


class EngineError(Exception):
    pass


def _attack_size(w: int, h: int, attack_res: int) -> tuple[int, int]:
    scale = min(1.0, attack_res / max(w, h))
    nw = max(32, (round(w * scale) // 32) * 32)
    nh = max(32, (round(h * scale) // 32) * 32)
    return nw, nh


def _to_tensor(im: Image.Image, device: torch.device, dtype: torch.dtype) -> torch.Tensor:
    arr = np.asarray(im, dtype=np.float32) / 127.5 - 1.0
    t = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)
    return t.to(device=device, dtype=dtype)


def protect_image(
    image: Image.Image,
    vae,
    config,
    seed: int,
    device: str = "cuda",
    target: torch.Tensor | None = None,
    cancel_check=None,
    progress_cb=None,
    deterministic: bool = True,
) -> tuple[Image.Image, dict]:
    """Optimize an L-inf-bounded perturbation against the VAE encoder.

    image: full-resolution RGB PIL image. target: optional latent embedding
    (defaults to zeros, the reference demo's setting). deterministic: use
    reproducible cuDNN kernels (the shipped behavior; the benchmark disables it
    to quantify the cost). Returns (protected RGB PIL image, stats). Dimensions
    are preserved exactly; the perturbation is optimized at `attack_res` and
    upsampled (bicubic + re-projection keeps the L-inf bound).
    """
    started = time.monotonic()
    dev = torch.device(device)
    dtype = torch.float16 if dev.type == "cuda" else torch.float32
    eps, iters, step_size = config.eps, config.iters, config.step_size
    check_every = 20
    # Wall-clock guard: CUDA-level hangs on shared-GPU Windows deployments (driver
    # reset under sustained load) otherwise block the worker forever. A deterministic
    # failure lets the job fail cleanly and be retried.
    max_seconds = 60 + iters * 2.5

    if deterministic:
        from .models import enable_deterministic_ops

        enable_deterministic_ops()

    aw, ah = _attack_size(image.width, image.height, config.attack_res)
    attack_view = image.resize((aw, ah), Image.LANCZOS) if (aw, ah) != image.size else image

    x = _to_tensor(attack_view, dev, dtype)

    vae_dtype = next(vae.parameters()).dtype

    # The optimizer state runs in fp32 like the reference (half input + fp32 noise
    # promotes there); the encoder input stays in the VAE's dtype under autocast.
    g = torch.Generator(device=dev)
    g.manual_seed(int(seed))
    x_adv = x.float() + (torch.rand(x.shape, generator=g, device=dev) * 2 * eps - eps)

    final_loss = float("nan")
    with torch.autocast(dev.type, enabled=dev.type == "cuda"):
        for i in range(iters):
            if time.monotonic() - started > max_seconds:
                raise EngineError(
                    "Optimization exceeded the processing budget for this profile "
                    "(GPU/driver stall). Retry, or use a different profile."
                )
            if cancel_check is not None and i % check_every == 0:
                if cancel_check():
                    raise ProtectionCancelled()
            actual_step_size = step_size - (step_size - step_size / 100) / iters * i

            x_adv.requires_grad_(True)
            # Checkpointed encode: the forward is recomputed during backward, capping
            # activation memory so the optimization stays within a shared-VRAM GPU
            # (identical gradients, modest time cost).
            encoded = torch.utils.checkpoint.checkpoint(
                vae.encode, x_adv.to(vae_dtype), use_reentrant=False
            )
            latent = encoded.latent_dist.mean
            diff = latent if target is None else latent - target
            loss = diff.norm()
            if not torch.isfinite(loss):
                raise EngineError("Attack optimization diverged (non-finite loss).")
            grad, = torch.autograd.grad(loss, [x_adv])
            x_adv = x_adv - grad.detach().sign() * actual_step_size
            x_adv = torch.minimum(torch.maximum(x_adv, x - eps), x + eps)
            x_adv = torch.clamp(x_adv, -1.0, 1.0)
            x_adv.grad = None
            final_loss = float(loss.detach().float())

            if progress_cb is not None and (i % check_every == 0 or i == iters - 1):
                progress_cb((i + 1) / iters)

    if not torch.isfinite(x_adv).all():
        raise EngineError("Attack optimization produced non-finite pixels.")

    # Perturbation in [-1,1] space, upsampled to full resolution, re-projected to the bound.
    delta = (x_adv.detach() - x.float())
    if delta.shape[-1] != image.width or delta.shape[-2] != image.height:
        delta = F.interpolate(delta, size=(image.height, image.width), mode="bicubic", align_corners=False)
    delta = torch.clamp(delta, -eps, eps)

    full = _to_tensor(image, torch.device("cpu"), torch.float32)
    protected = torch.clamp(full + delta.cpu(), -1.0, 1.0)
    arr = ((protected.squeeze(0).permute(1, 2, 0).numpy() + 1.0) * 127.5).round().clip(0, 255).astype(np.uint8)
    output = Image.fromarray(arr, mode="RGB")

    delta_u8 = np.abs(arr.astype(np.int16) - np.asarray(image, dtype=np.int16))
    stats = {
        "attack_resolution": [aw, ah],
        "iterations": iters,
        "final_loss": round(final_loss, 6),
        "max_delta_8bit": int(delta_u8.max()),
        "mean_delta_8bit": round(float(delta_u8.mean()), 4),
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "target_embedding": "zero (reference demo default)",
    }
    if dev.type == "cuda":
        torch.cuda.empty_cache()
    return output, stats
