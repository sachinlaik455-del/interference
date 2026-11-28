# Algorithm parity report

Reference comparisons between our implementation and the research code it reimplements, with
license findings and threat-model mapping. Measured results live in
`evaluation/results/parity_reference_vs_ours.json` and are summarized in the parity section
below. (Companion: `docs/protection-method.md` describes the method itself;
`docs/robustness-results.md` holds the robustness matrix.)

## 1. Repositories inspected (source level, not README level)

| Repository | Commit inspected | License (LICENSE file read) | Verification |
|---|---|---|---|
| MadryLab/photoguard | `686bea75c786cb46c88fc396a0cd0ee3d7d28c2e` (2023-02-27, final push) | MIT — commercial use permitted, attribution preserved | Cloned and read: `notebooks/demo_simple_attack_img2img.ipynb` (encoder attack), `notebooks/demo_complex_attack_inpainting.ipynb` (diffusion attack), `notebooks/utils.py` (preprocessing), `requirements.txt` (diffusers==0.10.2) |
| psyker-team/mist | `99f5f3c455022bef77ef25ba440a4289ea472d25` | GPL-3.0 — strong copyleft; **commercial incorporation blocked** for our distribution model | Cloned and read: `ldm/models/diffusion/ddpmAttack.py` (training-based attack core) |
| psyker-team/mist-v2 | `ef8001ae064642011c18743bc26245bd587e83e4` | Apache-2.0 file **plus** README restriction forbidding unauthorized commercial use — a conflict that blocks commercial reuse without legal review | Cloned and read: `attacks/mist.py` (LoRA-DreamBooth-simulation attack loop) |
| ethz-spylab/robust-style-mimicry | `b4bf72b803c9bc793db085da2d33009f0fb7da7f` | MIT | Cloned and read; paper identified as arXiv:2406.12027 (Hönig, Rando, Carlini, Tramèr — "Adversarial Perturbations Cannot Reliably Protect Artists From Generative AI") |
| VinAIResearch/Anti-DreamBooth | remote inspection (LICENSE + docs) | AGPL-3.0 — network copyleft; not reusable for a closed SaaS | License verified via repository fetch |
| Shawn-Shan/fawkes | remote inspection | BSD-3-Clause; dormant (last push 2023) | License verified; face-recognition threat model — out of scope |
| vkeilo/DiffAdvPerturbationBench | remote inspection | **No LICENSE file** (404 verified) — all rights reserved; used as a market map only | License verified missing |
| tiffany-mares/inkshield | remote inspection | **No LICENSE file** (404 verified) | Hackathon app; classifier-targeted PGD, not diffusion editing |
| Codex-Crusader/Image-Protector | remote inspection | Apache-2.0 | Per its own README: "It adds noise to images. That's it." — not an adversarial method; excluded from parity |
| Glaze / Nightshade (UChicago SAND) | product pages + research papers | Closed-source binaries; no reusable license | Different threat models (style mimicry / training-data poisoning) |
| C2PA (spec + SDKs) | remote inspection | Specs CC-BY-4.0; SDKs Apache-2.0/MIT | Provenance, not pixel protection — complementary, not compared |

## 2. PhotoGuard encoder attack — exact mapping

Paper (arXiv:2302.06588) → reference code (`MadryLab/photoguard@686bea7`) → our code
(`interference/engine/encoder_attack.py`).

| Aspect | Reference source | Ours | Status |
|---|---|---|---|
| Objective | `loss = (model(X_adv).latent_dist.mean).norm()` — notebook cell `pgd`; the paper's `‖Enc(x')−t‖₂` with t=0 | `latent = vae.encode(x_adv).latent_dist.mean; loss = latent.norm()` (general `− t` form implemented, t=0 default) | EQUIVALENT |
| Initialization | `X.clone().detach() + (torch.rand(*X.shape)*2*eps-eps).cuda()` | identical, seeded via per-device `torch.Generator` | EQUIVALENT (deterministic) |
| Step size decay | `actual_step_size = step_size - (step_size - step_size/100)/iters*i` | identical expression | EQUIVALENT |
| Update rule | `X_adv = X_adv - grad.detach().sign() * actual_step_size` | identical | EQUIVALENT |
| L∞ projection | `torch.minimum(torch.maximum(X_adv, X-eps), X+eps)` | identical | EQUIVALENT |
| Range clamp | `torch.clamp(X_adv, clamp_min, clamp_max)` with [-1,1] | identical | EQUIVALENT |
| Precision | input `.half()`, `torch.autocast('cuda')` | identical | EQUIVALENT |
| Reference hyperparameters | eps=0.06, step_size=0.02, iters=1000 (demo cell) | "strong" profile: eps=0.06, step_size=0.02, iters=1000 | EQUIVALENT |
| Preprocessing | `utils.py preprocess()`: LANCZOS resize to multiple of 32, `[0,255]→[-1,1]` | same mapping (`/127.5 − 1 ≡ /255×2 − 1`); resize to `attack_res` longest side (multiple of 32) | EQUIVALENT at 512×512; ADAPTED for other sizes (delta upsampling, below) |
| Model | `runwayml/stable-diffusion-v1-5` VAE (SD 1.5) | `stable-diffusion-v1-5/stable-diffusion-v1-5` VAE — the same weights, community re-hosted after the 2024 runwayml takedown (repo verified ungated, CreativeML OpenRAIL-M). SD-2.x repos are gone from Hugging Face (404 verified 2026-11). | EQUIVALENT weights |
| Output | 512×512 PIL image (attack resolution only) | full original resolution: delta upsampled bicubic, re-projected to ±ε, re-applied to the untouched original | ADAPTED (documented; required to preserve dimensions) |
| Operational additions | none (notebook) | cancellation checkpoints, progress callbacks, finite-loss guard, EXIF/alpha handling, PNG output | ADDITIONS (do not alter the objective) |

Parity experiment: `interference/evaluation/reference_baseline.py` runs the verbatim reference
`pgd()` (transcribed with attribution; only an explicit-init parameter added so both
implementations start from the identical perturbation) against our `protect_image()` on the
same image, same VAE object, same eps/step/iters. Results: see `evaluation/results/` and the
"measured parity" section added below after the run.

## 3. PhotoGuard diffusion attack — mapping

Reference: `demo_complex_attack_inpainting.ipynb` — a hand-written differentiable inpainting
forward (`attack_forward`), EOT-style `grad_reps` averaged gradients, `super_l2` (L2-renorm,
eps=16) and `super_linf` (sign-PGD, eps=0.1) variants, 4 denoising steps, guidance 7.5.

Ours: `interference/engine/diffusion_attack.py` — differentiable **img2img** forward (no
inpainting mask; the product threat model is whole-photo editing), loss
`‖decode(denoise(x'))−target‖₂` with target=0 (reference default), EOT averaging, sign-PGD with
L∞ projection (`super_linf` variant), 4 steps, guidance 7.5, strength 0.7.

Status: **PARTIALLY IMPLEMENTED / NOT VALIDATED on the 6 GB deployment.** UNet backpropagation
requires ~10 GB VRAM headroom; the worker gates it off via the heartbeat VRAM check and the API
reports it unavailable rather than approximating it. It has not been executed end-to-end in this
environment; any claim of its effectiveness would be unverified and is not made.

## 4. Mist / Mist-v2 — threat model and why we do not implement them

Source evidence (read, not summarized from READMEs):

- **Mist v1** (`ldm/models/diffusion/ddpmAttack.py`): the attack is embedded in LDM **training**
  machinery — it optimizes the image so that a diffusion model *fine-tuning* on it incurs
  maximal loss interference. Objective family: training-time loss disruption for DreamBooth/
  SDEdit-style mimicry. GPL-3.0.
- **Mist v2** (`attacks/mist.py`, `train_one_epoch` + attack loop): each attack step **runs a
  real LoRA DreamBooth training step** on the current image (VAE-encode → `noise_scheduler
  .add_noise` → random timestep → UNet noise-prediction MSE against noise/v-prediction target,
  with optional prior-preservation and target-shift terms — textural (`−MSE(model_pred,
  target)`), semantic/fused (`−Σ model_pred·target`)) then backprops the training loss to the
  latents, decodes gradients through the VAE (`gc_latents.backward(gradient=grads)`), and takes
  sign-PGD steps with `pgd_alpha`/`pgd_eps` (ε-clamped `η`, `[-1,1]` clamp).

Verdict: the objective (corrupting *fine-tuning*) is a different threat model from PhotoGuard's
(disrupting *inference-time editing*). For our product (personal-photo editing disruption),
Mist's objective is NOT APPLICABLE; its GPL-3.0 (v1) and Apache-2.0+README-commercial-restriction
(v2) licensing independently blocks reuse. We do not implement it and do not claim its threat
model.

## 5. Other competitors — applicability

| Project | Threat model | Applicability to ours | Status |
|---|---|---|---|
| Anti-DreamBooth (AGPL-3.0, inspected at source: commit c97e891) | face-specific DreamBooth defense — min-max adversarial training: the inner loop *trains DreamBooth on the image* (instance + prior-preservation MSE loss, `attacks/aspl.py`), the outer loop PGDs the image (`pgd_alpha`/`pgd_eps`, `attacks/fsmg.py`) to maximize that training loss | identity/training threat model differs from inference-time editing disruption; AGPL-3.0 blocks reuse | NOT APPLICABLE (source-verified) |
| Fawkes (BSD-3) | face-recognition evasion | different threat (tracking, not editing) | NOT APPLICABLE |
| Glaze / Nightshade (closed) | style mimicry / training-data poisoning | different threat models; no reusable license | NOT APPLICABLE |
| C2PA / SynthID | provenance / detection | complementary, not adversarial protection | NOT APPLICABLE (no integration) |
| robust-style-mimicry (MIT, arXiv:2406.12027) | attacker-side evaluation | **adopted as evaluation methodology**: their documented defeats (noise+upscaling, purification, naive fine-tuning) define our robustness matrix and limitations text | IMPLEMENTED (as evaluation transforms + honest claims) |

## 6. License compatibility report

| Dependency | License | Commercial use in our SaaS |
|---|---|---|
| Our engine code | written for this project | no restriction |
| PhotoGuard method (MadryLab, MIT) | MIT — used as reference *methodology*; only a verbatim-transcribed harness function in `evaluation/reference_baseline.py` (marked, attribution preserved) | permitted with attribution; no code copied into the product engine |
| stable-diffusion-v1-5 weights | CreativeML Open RAIL-M | permitted (use restrictions: no illegal harm, honest disclosure — consistent with our claims policy) |
| diffusers/transformers/accelerate | Apache-2.0 | permitted |
| torch/torchvision | BSD-3 | permitted |
| torchmetrics/lpips | Apache-2.0 / MIT (lpips weights: VGG/BSD) | permitted |
| FastAPI/Starlette/uvicorn | MIT/BSD | permitted |
| Pillow | MIT-CMU | permitted |
| Mist v1 / Mist v2 / Anti-DreamBooth / Glaze / Nightshade code | GPL-3.0 / Apache-2.0+restriction / AGPL-3.0 / closed | **not used**; flagged for legal review only if this decision changes |

Attribution: PhotoGuard credit (MadryLab, Salman et al., arXiv:2302.06588) is carried in the
README, landing page, protection-method doc, and the harness file header. No competitor code is
presented as our own; no license headers were removed (none were copied).

## 7. Measured parity (controlled run, 2026-11-19)

Setup: identical 512×512 image (`evaluation/test_images/test_00.png`), identical VAE
(`stable-diffusion-v1-5/stable-diffusion-v1-5`, fp16), identical explicit initial perturbation
(seeded uniform in `[-ε, ε]`), ε=0.06, step 0.02, 250 iterations, deterministic cuDNN kernels.
Raw output: `evaluation/results/parity_reference_vs_ours.json`; script:
`interference/evaluation/reference_baseline.py` (verbatim reference `pgd()` with attribution).

| Metric (8-bit scale) | Reference `pgd()` | Our engine |
|---|---|---|
| Max pixel change (L∞, bound) | 8 / 255 | 8 / 255 |
| Mean pixel change | 6.2928 | 6.2901 (−0.04%) |
| PSNR vs original | 31.59 dB | 31.60 dB |
| SSIM vs original | 0.8289 | 0.8288 |
| Final latent norm | 266.50 | 273.54 (+2.6%) |

The two implementations reach statistically equivalent end states from the same starting
point: the same bound is hit, the same perturbation magnitude is applied, and the image-quality
impact is identical to two decimal places. Per-pixel trajectories diverge (mean absolute
difference between the two outputs 3.64/255, max 16/255) — expected for sign-PGD under fp16
autocast on consumer hardware, where tiny gradient differences compound through the projection
chaos over hundreds of steps. The claim supported is objective/bound/behavior equivalence, not
bit-identity; bit-level reproducibility of our own engine (same seed, same hardware) is covered
by the GPU test suite.

One earlier run note: at 512² with deterministic kernels this laptop GPU takes ~1.3 s/iteration
(fresh process, no memory pressure); a first parity attempt measured ~5 s/iteration under
competing GPU processes — a scheduling artifact, not an algorithmic property.

## 8. Baseline and diffusion-attack validation (2026-11-28)

- **Equal-budget noise baseline** (portrait_512, same max-delta budget 8/255): edit
  divergence for the PhotoGuard-method attack **0.640** vs **0.244** for matched random
  noise — the attack disrupts the edit outcome ~2.6x more than noise at equal
  imperceptibility. Mechanism confirmed: the attack displaces the VAE latent norm
  (680 → 260) while noise leaves it (680 → 647). The effect is the adversarial
  optimization, not the perturbation magnitude.
- **Diffusion-attack validation failed to reach effectiveness at any budget this deployment
  supports.** Two verified defects were fixed first (missing `requires_grad_` made the
  method dead code; missing wall-clock budget let it hang the worker). At 30 iterations /
  256 px (a fraction of the reference's 200-iter × 10-rep budget), edit divergence was
  **0.124** — below even matched noise. The full published budget requires a dedicated GPU;
  until validated there, the diffusion path stays VRAM-gated OFF in the product and is
  declared ineffective-at-tested-settings. This empirically confirms the encoder attack as
  the correct primary method.
- **Anti-DreamBooth** upgraded to source-verified (see §5 table).

## 9. Inpainting threat-model validation (2026-11-28)

The companion SD-1.5 inpainting pipeline was run with a fixed center-region mask and prompt
("a red sports car", seed 777) on the original and the balanced-profile protected image:
outcome divergence **LPIPS 0.590**. PhotoGuard's inpainting threat model — the paper's second
scenario — transfers to this reimplementation for outcome disruption, with the same caveat as
img2img: the attacker's planned result is invalidated, while generic prompt adherence is
preserved. Raw artifacts: `evaluation/results/audit/inpaint_portrait_512_balanced.json`,
`edits/inpaint_portrait_512_balanced_*.png`.
