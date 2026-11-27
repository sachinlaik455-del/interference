# Protection method

## What we implement

The **encoder attack** from *PhotoGuard* — "Raising the Cost of Malicious AI-Powered Image
Editing" (Salman, Ilyas, et al., arXiv:2302.06588, MadryLab) — the "imbuing" objective that
makes a Stable Diffusion encoder map the protected image to a degenerate latent, so downstream
img2img/inpainting pipelines produce degraded or nonsensical output.

**Objective.** Given input image `x` in `[-1,1]^{3×H×W}` and target embedding `t` (default zero,
the reference demo's setting; the general form is implemented), find `x'` minimizing

```
L(x') = ‖ Enc(x') − t ‖₂        Enc = Stable Diffusion VAE encoder (latent distribution mean)
```

subject to `‖x' − x‖∞ ≤ ε` and `x' ∈ [−1, 1]`.

**Optimizer.** Sign-PGD, exactly as in the reference notebook
(`MadryLab/photoguard@686bea7`, `demo_simple_attack_img2img.ipynb`):

- init: `x' = x + U(−ε, ε)`
- step size decays linearly from `step_size` to `step_size/100` over the run
- update `x' ← x' − sign(∇L) · step`, then project to `[x−ε, x+ε]` (L∞ ball), then clamp to `[−1,1]`
- fp16 input and `torch.autocast("cuda")`, matching the reference

**Reference parameters** (used by our "Strong" profile): `ε = 0.06`, `step_size = 0.02`,
`iters = 1000`. The paper notes `ε ≈ 0.06` keeps the perturbation visually imperceptible.

## Model dependency

`stable-diffusion-v1-5/stable-diffusion-v1-5` — its VAE (`AutoencoderKL`). The original
`runwayml/stable-diffusion-v1-5` checkpoint was removed from Hugging Face in 2024 and the
`stabilityai/stable-diffusion-2*` repositories were also removed (verified 2026-11, 404);
we therefore use the community re-host of the exact SD 1.5 checkpoint the reference
notebooks used. It is publicly downloadable without authentication gates, uses the same VAE
architecture and scaling, and is one of the checkpoint families evaluated in the paper. Its
license (CreativeML Open RAIL-M) permits commercial use.

## Engineering deltas from the reference (and why)

The reference is a notebook; the deltas below are the entire difference between our engine and
it. No algorithmic step was weakened or replaced.

1. **General target embedding.** The reference demo minimizes `‖Enc(x')‖` (target = zero). Our
   implementation keeps the paper's general form `‖Enc(x') − t‖` with `t = 0` as the default,
   matching the demo exactly.
2. **Full-resolution output.** The reference optimizes at 512 px and returns a 512 px result.
   Our engine optimizes at `attack_resolution` (longest side, multiples of 32) and upsamples the
   *perturbation* (bicubic, then re-projection to the ε-ball) back onto the full-resolution
   original. Output dimensions are preserved exactly.
3. **Intake handling.** EXIF orientation is applied before optimization; alpha channels are
   flattened onto white; output is always PNG (lossless — JPEG output would partially destroy
   the perturbation being sold). These steps are disclosed in the report.
4. **Determinism.** The initial perturbation is drawn from a seeded per-device torch generator;
   the objective uses `latent_dist.mean` (deterministic, no sampling noise). Same seed +
   software + hardware gives reproducible output on the same deployment (covered by a GPU
   test that asserts byte equality); the guarantee is contingent on cuDNN determinism for the
   chosen hardware and library versions and is not a cross-hardware promise.
5. **Operational safeguards.** Cancellation checkpoints every 20 iterations, real progress
   callbacks, non-finite-loss guard, VRAM cache cleanup.
6. **Profiles.** Balanced (250 iters), Strong (reference, 1000 iters), Research (ε = 0.10,
   2000 iters, 768 px — stronger and potentially faintly visible in flat areas). The profile
   differences are real optimization parameters, evaluated separately.

## The diffusion attack (experimental)

`interference/evaluation`+`engine/diffusion_attack.py` also implements the paper's **diffusion
attack**: a differentiable img2img denoising forward (4 steps, classifier-free guidance 7.5,
DDIM), loss `‖ decode(denoise(x')) − target ‖₂` with EOT-averaged gradients over noise draws and
L∞ projection — the `super_linf` variant of the reference `demo_complex_attack_inpainting.ipynb`.

It requires backpropagating through the UNet and is therefore exposed only when the worker
reports ≥ 10 GB of free VRAM (heartbeat-gated). On the 6 GB evaluation deployment it is shown as
unavailable rather than approximated. It has **not** been validated end-to-end on this
deployment; that is stated wherever it appears.

## What this method is not

- It is not a general "deepfake blocker". It targets diffusion editing pipelines generally and
  provides no face/identity-specific guarantee.
- It is not robust by construction: transformations (resize, JPEG/WebP, blur, denoise, noise +
  upscale purification) and adaptive attackers reduce or remove its effect. See
  `evaluation.md` and Hoenig et al., arXiv:2406.12027.

## License and credit

The method and the reference implementation belong to MadryLab and the paper's authors (MIT
license, commit `686bea75c786cb46c88fc396a0cd0ee3d7d28c2e` inspected). This repository is an
independent reimplementation from the published methodology and reference notebook; no source
code was copied. Product naming must not imply that this is original research.
