# Third-party notices and attributions

This product is proprietary (see LICENSE). It builds on the following research and
software; this file records the required attributions and license facts.

## Research attribution

- **PhotoGuard** — "Raising the Cost of Malicious AI-Powered Image Editing", Salman et al.,
  arXiv:2302.06588 (MadryLab). The encoder attack ("imbuing") implemented in
  `interference/engine/encoder_attack.py` is an independent reimplementation of the published
  method. Reference implementation: github.com/MadryLab/photoguard (MIT), inspected as
  reference at commit 686bea75c786cb46c88fc396a0cd0ee3d7d28c2e; no source code copied into
  this repository. A verbatim-attributed transcription used only for parity testing lives in
  `interference/evaluation/reference_baseline.py`.
- **Adversarial Perturbations Cannot Reliably Protect Artists From Generative AI** — Hoenig,
  Rando, Carlini, Tramèr, arXiv:2406.12027. Source of the documented robustness limits
  (noise+upscaling, purification, adaptive fine-tuning) reflected in our claims and tests.
  Reference repo: github.com/ethz-spylab/robust-style-mimicry (MIT).
- **Mist** (github.com/psyker-team/mist, GPL-3.0) and **Mist-v2**
  (github.com/psyker-team/mist-v2, Apache-2.0 with an additional non-commercial restriction
  in its README): reference-only. NO code, weights, or assets from either are included in
  this product. Anti-DreamBooth (AGPL-3.0) and Glaze/Nightshade (closed-source): not used.

## Model weights

- `stable-diffusion-v1-5/stable-diffusion-v1-5` (community re-host of the PhotoGuard reference
  checkpoint) — CreativeML Open RAIL-M license: free for commercial use subject to its
  use restrictions (no illegal harm; honest disclosure).
- `openai/clip-vit-base-patch32` (evaluation only) — MIT (code) / model card terms.
- LPIPS VGG backbone (evaluation only) — BSD-3 (weights) via torchvision.

## Software dependencies (as pinned in requirements.txt / frontend/package.json)

- FastAPI (MIT), Starlette (BSD-3), uvicorn (BSD-3), pydantic (MIT)
- torch / torchvision (BSD-3); diffusers, transformers, accelerate, safetensors, huggingface_hub (Apache-2.0)
- torchmetrics (Apache-2.0), lpips (MIT), numpy (BSD-3), Pillow (MIT-CMU), python-multipart (Apache-2.0)
- React, React DOM (MIT), react-router-dom (MIT); Vite (MIT), TypeScript (Apache-2.0)

The full dependency list of the built frontend bundle is in `frontend/package.json`;
transitive licenses are available via `npm --prefix frontend run build` and standard tooling.
