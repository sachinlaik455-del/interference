# Image Card

**Proprietary commercial software** — private repository, all rights reserved (see
`LICENSE`). Not open-source.

An image-protection web platform. Image Card applies a bounded, imperceptible adversarial
perturbation to photographs to raise the difficulty of unauthorized AI editing — a production
reimplementation of the **PhotoGuard** encoder-attack method (Salman et al., arXiv:2302.06588,
MIT-licensed reference code by MadryLab).

**What it does not do:** it does not make images impossible to edit, does not stop every model,
and does not survive all transformations. See `docs/evaluation.md` for measured results including
documented failure modes, and `docs/protection-method.md` for exactly what was reimplemented and
what was changed.

## Status: research preview

- Working end-to-end: register → upload → protect (real GPU optimization) → inspect/compare at
  full resolution → quality report → download → delete.
- Free plan: 30 jobs/month, 500 MB storage, 30-day retention (server-enforced).
- Paid plans are planned, not implemented.

## Get the code

```bash
git clone https://github.com/sachinlaik455-del/interference.git
cd interference
```

Or download the ZIP from the green **Code** button on GitHub. The ZIP contains the complete
application: backend, frontend source, prebuilt `frontend/dist`, tests, docs and evaluation
fixtures. The four third-party research repositories under `.research/` are git submodules
and are therefore not included in the ZIP; fetch them only if you want the reference
implementations:

```bash
git submodule update --init --recursive
```

## Requirements

- Python 3.12+ (tested on 3.14), CUDA GPU recommended (tested on 6 GB RTX 3050; the encoder
  attack also runs on CPU but is slow)
- Node 20+ for the frontend build (prebuilt `frontend/dist` is committed for deployment)

## Setup

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # Windows; CUDA 12.6 wheels for torch

# Optional: rebuild the SPA. A prebuilt frontend/dist is committed and served by the API.
npm --prefix frontend install
npm --prefix frontend run build
```

On Linux/macOS use the usual venv paths. Without a CUDA GPU, install plain `torch` from PyPI;
the engine falls back to CPU/MPS automatically.

## Run

```bash
# Development: API server + GPU worker in one console
.venv/Scripts/python run.py

# Production: two processes
.venv/Scripts/python -m uvicorn interference.server.app:create_app --factory --host 127.0.0.1 --port 8734
.venv/Scripts/python -m interference.worker.main
```

Open http://127.0.0.1:8734. The first protection job downloads the Stable Diffusion 1.5 model
(~2.5 GB, fp16, community re-host of the PhotoGuard reference checkpoint) into the local
Hugging Face cache.

## Tests

```bash
.venv/Scripts/python -m pytest tests -x -q                        # unit + integration (no GPU)
.venv/Scripts/python -m pytest tests/test_engine_gpu.py -m gpu    # real engine on GPU
```

## Configuration

All limits are environment variables (see `interference/server/config.py`): upload size, pixel
count, batch size, job timeout, monthly quota, retention days, rate limits, bind host/port,
secure-cookie flag, and the SD model id. Secrets live in `data/secret_key` (auto-generated) or
`INTERFERENCE_SECRET_KEY`.

## Layout

- `interference/engine/` — protection engine (no web dependencies): PhotoGuard-method attacks,
  image intake, profiles, metrics
- `interference/server/` — FastAPI app: auth, uploads, jobs, reports, limits
- `interference/worker/` — queue worker: validation, processing, evaluation stages, stale-job
  recovery, retention cleanup
- `interference/evaluation/` — robustness/edit-divergence evaluation harness
- `frontend/` — React SPA (comparison viewer with synchronized zoom, slider, delta loupe)
- `docs/` — architecture, protection method, evaluation, security & privacy, deployment

## Working together

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the development loop, test commands and review
workflow. The short version:

1. Branch from `main`: `git switch -c feature/short-name`.
2. Run the CPU suite before pushing: `python -m pytest tests -x -q`.
3. Open a pull request describing what changed, why, and what you measured.

## License and attribution

The Image Card code is proprietary (all rights reserved; see [`LICENSE`](LICENSE)) — this
repository is private and the product is not open-source. The protection method is an
independent reimplementation of PhotoGuard (MadryLab, MIT) — the reimplementation is
independent engineering; no code was copied from the research repository. Third-party
licenses, model-weight terms and required attributions: [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).
Model weights: `stable-diffusion-v1-5/stable-diffusion-v1-5`, CreativeML Open RAIL-M license.
Research findings about the limits of perturbation-based protection are cited in the docs.
