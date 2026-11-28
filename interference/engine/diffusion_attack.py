"""PhotoGuard diffusion attack (experimental): optimize through a differentiable
img2img denoising forward.

Reference: MadryLab/photoguard demo_complex_attack_inpainting.ipynb — the loss is the
L2 distance between the fully-denoised output and a target (zero in the reference
demo), with gradients averaged over random-noise draws (EOT-style) and either L2-renorm
(super_l2) or L-inf sign-PGD (super_linf) projection. We implement the L-inf variant
with a differentiable img2img forward (no inpainting mask) since the product threat
model is whole-photo editing.

This attack backpropagates through the UNet; it needs substantially more VRAM than the
encoder attack and is only exposed when the deployment has the headroom for it.
"""
import time

import numpy as np
import torch
from PIL import Image
from torch.nn import functional as F

from .encoder_attack import ProtectionCancelled, _attack_size, _to_tensor

VAE_SCALE = 0.18215


def protect_image(
    image: Image.Image,
    pipe,
    config,
    seed: int,
    device: str = "cuda",
    strength: float = 0.7,
    guidance_scale: float = 7.5,
    num_inference_steps: int = 4,
    grad_reps: int = 1,
    cancel_check=None,
    progress_cb=None,
) -> tuple[Image.Image, dict]:
    started = time.monotonic()
    dev = torch.device(device)
    dtype = torch.float16 if dev.type == "cuda" else torch.float32
    unet, vae, scheduler = pipe.unet, pipe.vae, pipe.scheduler
    scheduler.set_timesteps(num_inference_steps, device=dev)

    aw, ah = _attack_size(image.width, image.height, config.attack_res)
    attack_view = image.resize((aw, ah), Image.LANCZOS) if (aw, ah) != image.size else image
    x = _to_tensor(attack_view, dev, dtype)
    x_adv = x.clone()

    g = torch.Generator(device=dev)
    g.manual_seed(int(seed))
    init_noise = torch.randn(
        (1, 4, ah // 8, aw // 8), generator=g, device=dev, dtype=dtype
    )

    t_start = max(1, int(num_inference_steps * strength))
    timesteps = scheduler.timesteps[num_inference_steps - t_start :]

    prompt_embeds = pipe._encode_prompt(
        "", dev, num_images_per_prompt=1, do_classifier_free_guidance=True, negative_prompt=None
    ).detach()

    check_every = 5
    final_loss = float("nan")
    # Wall-clock budget: long UNet-backprop sessions can trip driver resets on
    # shared-VRAM Windows GPUs (same class as the strong encoder-profile hang);
    # fail deterministically instead of hanging the worker.
    max_seconds = 120 + config.iters * 15
    guard_started = time.monotonic()
    for it in range(config.iters):
        if time.monotonic() - guard_started > max_seconds:
            from .encoder_attack import EngineError

            raise EngineError(
                "Diffusion-attack optimization exceeded the processing budget "
                "(GPU/driver stall). Retry, or use the encoder-attack profiles."
            )
        x_adv = x_adv.detach().requires_grad_(True)
        if cancel_check is not None and it % check_every == 0:
            if cancel_check():
                raise ProtectionCancelled()

        total_grad = None
        losses = []
        for _ in range(grad_reps):
            noise = torch.randn(init_noise.shape, device=dev, dtype=dtype)
            latents = scheduler.add_noise(
                vae.encode(x_adv).latent_dist.mean * VAE_SCALE, noise, timesteps[:1]
            )
            for t in timesteps:
                latent_model_input = torch.cat([latents] * 2)
                noise_pred = unet(
                    latent_model_input, t, encoder_hidden_states=prompt_embeds
                ).sample
                noise_pred_uncond, noise_pred_text = noise_pred.chunk(2)
                noise_pred = noise_pred_uncond + guidance_scale * (
                    noise_pred_text - noise_pred_uncond
                )
                latents = scheduler.step(noise_pred, t, latents).prev_sample
            decoded = vae.decode(latents / VAE_SCALE).sample
            loss = (decoded - torch.zeros_like(decoded)).norm(p=2)
            if not torch.isfinite(loss):
                raise EngineError("Diffusion attack diverged (non-finite loss).")
            grad, = torch.autograd.grad(loss, [x_adv])
            total_grad = grad if total_grad is None else total_grad + grad
            losses.append(float(loss.detach()))

        final_loss = sum(losses) / len(losses)
        x_adv = x_adv - total_grad.detach().sign() * config.step_size
        x_adv = torch.minimum(torch.maximum(x_adv, x - config.eps), x + config.eps)
        x_adv = torch.clamp(x_adv, -1.0, 1.0)

        if progress_cb is not None and (it % check_every == 0 or it == config.iters - 1):
            progress_cb((it + 1) / config.iters)

    delta = (x_adv.detach() - x).float()
    if delta.shape[-1] != image.width or delta.shape[-2] != image.height:
        delta = F.interpolate(delta, size=(image.height, image.width), mode="bicubic", align_corners=False)
    delta = torch.clamp(delta, -config.eps, config.eps)

    full = _to_tensor(image, torch.device("cpu"), torch.float32)
    protected = torch.clamp(full + delta.cpu(), -1.0, 1.0)
    arr = ((protected.squeeze(0).permute(1, 2, 0).numpy() + 1.0) * 127.5).round().clip(0, 255).astype(np.uint8)
    output = Image.fromarray(arr, mode="RGB")

    delta_u8 = np.abs(arr.astype(np.int16) - np.asarray(image, dtype=np.int16))
    stats = {
        "attack_resolution": [aw, ah],
        "iterations": config.iters,
        "num_inference_steps": num_inference_steps,
        "strength": strength,
        "grad_reps": grad_reps,
        "final_loss": round(final_loss, 4),
        "max_delta_8bit": int(delta_u8.max()),
        "mean_delta_8bit": round(float(delta_u8.mean()), 4),
        "elapsed_seconds": round(time.monotonic() - started, 2),
    }
    if dev.type == "cuda":
        torch.cuda.empty_cache()
    return output, stats
