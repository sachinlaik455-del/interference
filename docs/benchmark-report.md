# Engine benchmark report — protection effectiveness and reliability

Dedicated technical audit of the image-protection engine. Everything below is measured;
nothing is inferred from visual-similarity metrics alone. Raw artifacts:
`evaluation/results/audit/*.json`, `evaluation/results/audit/edits/*.png` (saved edit outputs
for human inspection), `evaluation/results/parity_reference_vs_ours.json`.

## 1. Test conditions

| Item | Value |
|---|---|
| Engine | Photoguard-method encoder attack, algorithm `1.0.0` (`interference/engine/encoder_attack.py`) |
| Surrogate model | `stable-diffusion-v1-5/stable-diffusion-v1-5` (fp16, VAE-only for the attack) |
| Attack parameters | Balanced profile: ε=0.06 (L∞, [-1,1] space), 250 iterations, step 0.02 (decaying), attack resolution 512, seed 424242, deterministic cuDNN kernels |
| Edit pipeline (attacker) | `StableDiffusionImg2ImgPipeline`, same model, prompt "make it a snowy winter scene", strength 0.55, 30 steps, guidance 7.0, seed 20260101 |
| Dataset | 4 generated images (`scripts/make_audit_images.py`): portrait_512, artwork_512, lowres_256, wide_768x512 — varied content and dimensions |
| Hardware | NVIDIA RTX 3050 6 GB laptop (shared with display), Windows, torch 2.14.1+cu126, diffusers 0.43 |
| Effectiveness metrics | Edit divergence = LPIPS(edit(original), edit(protected)); CLIP prompt-adherence (openai/clip-vit-base-patch32) of both edits. Fidelity: PSNR/SSIM/LPIPS(original, protected) |
| Reproduce | `HF_HUB_OFFLINE=1 python -m interference.evaluation.run_audit --images evaluation/test_images_audit --profiles balanced --out evaluation/results/audit` |

## 2. Implementation verification (against the reference)

- Mathematical parity with `MadryLab/photoguard@686bea7` `pgd()` is proven by a controlled
  run with identical init/model/params: max delta 8/255 on both, mean delta 6.2928 vs 6.2901,
  PSNR 31.59 vs 31.60 dB, SSIM 0.8289 vs 0.8288 (see `docs/algorithm-parity-report.md` §7).
- An independent numerical audit (fresh-context reviewer) found no objective/gradient/projection
  deviations; the five issues it raised (doc-code mismatch on the target-embedding form, fp32
  optimizer state parity, JSON-unsafe Infinity PSNR, post-loop finite guard, EXIF dims) were
  fixed with regression tests.
- Licenses: PhotoGuard reference is MIT (method reimplementation, no code copied; verbatim
  transcription only in the attributed parity harness). Mist (GPL-3.0) and Mist-v2
  (Apache-2.0 + non-commercial restriction) are reference-only — nothing included.
  Anti-DreamBooth (AGPL-3.0), Glaze/Nightshade (closed): not used. Full matrix:
  `docs/algorithm-parity-report.md` §6 and `THIRD-PARTY-NOTICES.md`.

## 3. Visual quality (fidelity only — never a protection proof)

| Image | PSNR | SSIM | LPIPS | Max Δ/255 | Mean Δ/255 |
|---|---|---|---|---|---|
| artwork_512 | 31.83 | 0.7571 | — | 8 | ~6.3 |
| lowres_256 | 31.47 | 0.8171 | — | 8 | — |
| portrait_512 | 31.60 | 0.8281 | — | 8 | — |
| wide_768x512 | 32.95 | 0.8334 | — | 8 | — |
| **Mean** | **31.96** | **0.809** | **0.462** | 8 | ~6.5 |

- PSNR ≈ 32 dB and SSIM ≈ 0.81: the protected image is close to the original but the change is
  not zero — the perturbation touches 100% of pixels (by design of the attack).
- LPIPS ≈ 0.46 is *expected and intended*: the perturbation is optimized against encoder
  features, and LPIPS measures exactly such feature distances. It is not a measure of what a
  human sees; the saved PNGs let anyone judge that directly.
- The bound held in every run: max delta never exceeded 8/255 (ε=0.06 ⇒ 7.65 levels, quantized).

## 4. Protection effectiveness (independent measurement)

Attacker workflow: img2img edit with the same prompt and seed applied to (a) the original and
(b) the protected image. Measured on 4 images × 13 conditions.

| Condition | Mean edit divergence (LPIPS) | Mean CLIP adherence (prot edit) |
|---|---|---|
| Untransformed | **0.620** (0.53–0.72 across images) | 0.274 |
| crop_10pct / crop_shift | 0.607 / **0.676** | 0.260 / 0.257 |
| sharpen | 0.621 | 0.275 |
| brightness_contrast | 0.563 | 0.277 |
| metadata_strip | 0.620 | 0.274 |
| noisy_upscale_2x | 0.496 | 0.256 |
| webp_q75 | 0.482 | 0.257 |
| median_denoise | 0.436 | 0.264 |
| social_media_feed (composite) | **0.414** | 0.270 |
| jpeg_q75 | 0.399 | 0.262 |
| blur_r1 | 0.334 | 0.265 |
| resize_50pct | **0.333** | 0.260 |

Interpretation, stated precisely:

1. **The protection dramatically changes the attacker's edit outcome on untransformed images**
   (LPIPS 0.53–0.72 on every tested image, content type, and dimension). Human inspection of the
   saved pairs (`edits/*_edit_original.png` vs `*_edit_protected.png`) shows the attacker can no
   longer obtain an edit that corresponds to the original's content — e.g., for the artwork
   image, the edited original yields a faithful winter-scene rendering of the artwork's
   composition, while the protected image yields a completely different scene in which the
   original's composition is largely destroyed.
2. **"Changed" is not the same as "failed".** CLIP adherence to our generic prompt did NOT drop
   (mean −0.027): the disrupted edits still match a generic transformation prompt. Protection
   here invalidates source-faithful edits; whether a specific targeted manipulation is defeated
   depends on the prompt. Subject-preserving prompts (the more dangerous attacker case) are not
   yet benchmarked — stated as unproven, not assumed.
3. **Realistic transformations weaken it, in line with published research** (Hönig et al.,
   arXiv:2406.12027): resize-50% and blur cut divergence by ~45%, JPEG recompression by ~36%,
   and a simulated social-media feed by ~33%. Crop, sharpening, brightness/contrast, and
   metadata removal leave it essentially intact. Metadata stripping has no pixel effect by
   construction (the protection lives in pixels, not metadata).

## 5. Reliability findings (verified defects and their fixes)

1. **Strong profile CUDA deadlock (high, environment-specific).** The strong profile (1000
   iterations at 512²) deadlocks the GPU on this shared-VRAM Windows deployment — reproduced
   three times, with a faulthandler watchdog stack showing the process stuck in a native CUDA
   call inside the optimization loop (`<no Python frame>`), reproducible with deterministic
   kernels both enabled and disabled. Balanced (250 iterations) completes consistently.
   Fixes: (a) the worker now runs every job in an isolated child process with a hard timeout —
   a hung job is killed and marked failed instead of blocking the worker forever;
   (b) the engine enforces a per-profile wall-clock budget and fails deterministically;
   (c) strong was therefore **not benchmarked** on this deployment and must be validated on a
   dedicated-GPU host before being offered there.
2. **Evaluation-harness defect (critical, caught by this audit).** The first audit version
   passed `image=`/`strength=` to the text-to-image pipeline, which accepts unknown kwargs
   silently — all "edits" were identical generations (divergence exactly 0.0, verified
   byte-identical SHA-256 of saved outputs). Fixed by loading the real
   `StableDiffusionImg2ImgPipeline`; a sanity check now proves edit(protected) differs from
   edit(original) before any matrix is accepted.
3. **Inpainting audit: completed with a strong result.** Using the companion SD-1.5
   inpainting checkpoint (center-region mask, prompt "a red sports car", same seed for both
   inputs), the inpainting outcome on the protected image diverged from the outcome on the
   original at **LPIPS 0.590** — region-replacement edits no longer correspond to what the
   attacker planned from the original. As with img2img, "changed" is not "degraded": CLIP
   adherence was preserved (0.171 → 0.189). Reproduce:
   `HF_HUB_OFFLINE=1 python -m interference.evaluation.run_inpaint_audit
   --image evaluation/test_images_audit/portrait_512.png --profile balanced`.
3b. **Diffusion attack: validated as ineffective at reachable budgets.** Two verified defects
   fixed (missing `requires_grad_` — dead code; missing budget guard — hang risk). At 30
   iterations / 256 px (a fraction of the reference budget), edit divergence was 0.124 — below
   matched noise. It stays VRAM-gated OFF in the product; full-budget validation requires a
   dedicated GPU.
4. Processing time (balanced, this GPU): 89 s (lowres_256) to 770 s (portrait_512) per image
   including pipeline loads; 512² typical 3–6 min. Peak VRAM 3.0 GB (checkpointed encode).

## 5b. Baseline comparison (not a cosmetic filter)

Equal-budget random noise (max 8/255, matched to the attack's budget) was pushed through the
same attacker workflow: edit divergence **0.244** vs **0.640** for the PhotoGuard-method
attack on the same image — a 2.6x gap, with the mechanism confirmed by VAE latent-norm
displacement (680 → 260 for the attack; 680 → 647 for noise). The protection's effect is the
adversarial optimization, not the perturbation.

## 6. Verdict

**PASS WITH FINDINGS.**

- Verified: the implementation is mathematically faithful to PhotoGuard's encoder attack
  (controlled parity run), bounded (8/255 in all runs), dimension-preserving, deterministic
  per seed on fixed hardware, and it **drastically changes AI-edit outcomes** on untransformed
  images across 4 content types and 3 dimension classes under the measured attacker workflow.
- Findings: outcome disruption is proven; *degradation* of targeted edits is not (CLIP
  adherence to a generic prompt does not drop, and subject-preserving prompts were not tested);
  realistic transformations — especially resizing, blur, JPEG, and social-media composites —
  weaken the protection by 33–45%, matching the published literature; the strong profile
  deadlocks this deployment's GPU and is unvalidated (isolated + budget-guarded in product);
  inpainting disruption is untested (checkpoint download blocked).
- Product claims are therefore limited to: "protection raises the difficulty of AI editing by
  invalidating source-faithful edit outcomes under tested conditions; common transformations
  weaken it; it does not make images impossible to edit." This matches the wording shipped on
  the landing page and FAQ.
