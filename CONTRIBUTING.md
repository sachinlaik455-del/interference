# Contributing

Interference is a research preview. The most useful contributions are correctness fixes,
security hardening, honest evaluation results, and UX improvements to the protection
workflow. Read `docs/protection-method.md` and `docs/evaluation.md` before changing the
engine or making protection claims.

## First setup

```bash
git clone https://github.com/sachinlaik455-del/interference.git
cd interference
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # Windows; Linux/macOS: .venv/bin/pip
```

`requirements.txt` pulls CUDA 12.6 torch wheels. Without a CUDA GPU, install plain
`torch`/`torchvision` from PyPI first; the engine falls back to CPU or MPS.

The SPA is committed as `frontend/dist`, so Node is optional. Rebuild it only when you
change `frontend/src`:

```bash
npm --prefix frontend install
npm --prefix frontend run build
```

The research reference repositories are submodules. They are not needed to run the
product:

```bash
git submodule update --init --recursive
```

## Run

```bash
.venv/Scripts/python run.py          # API + worker on http://127.0.0.1:8734
```

The first protection job downloads the Stable Diffusion checkpoint (~2.5 GB) into the
Hugging Face cache. Data, uploads, logs and the session secret live in `data/`, which is
git-ignored.

## Tests

```bash
.venv/Scripts/python -m pytest tests -x -q                        # CPU + integration
.venv/Scripts/python -m pytest tests/test_engine_gpu.py -m gpu    # real engine, needs GPU
```

Run the CPU suite before every push. If you change the attack, transforms or metrics,
add a test and include the measured numbers in the pull request.

## Code map

| Path | Responsibility |
| --- | --- |
| `interference/engine/` | PhotoGuard-method attack, preprocessing, profiles, metrics |
| `interference/server/` | FastAPI app: auth, uploads, jobs, reports, limits |
| `interference/worker/` | Queue worker: validation, protection, evaluation, cleanup |
| `interference/evaluation/` | Robustness and edit-divergence harness |
| `frontend/` | React SPA and design tokens |
| `tests/` | CPU/integration suite and the GPU-marked engine test |
| `docs/` | Architecture, method, evaluation, security, deployment |

## Workflow

1. Branch from `main`: `git switch -c feature/short-name` or `fix/short-name`.
2. Keep changes focused; avoid drive-by refactors in the same pull request.
3. Run the CPU suite and the frontend build if you touched the UI.
4. Open a pull request with:
   - what changed and why,
   - user-visible or security impact,
   - test commands and measured results,
   - screenshots for UI changes.
5. Do not merge your own PR without a review from the other maintainer.

## Review checklist

- **Correctness:** does the change preserve the attack's bounds (`eps`, pixel range) and
  the documented guarantees?
- **Security:** uploads, auth, quotas, path handling and job ownership are sensitive.
  Add a regression test for every security fix.
- **Claims:** protection is probabilistic and transform-dependent. Do not describe it as
  unbreakable or as a certificate. Update `docs/evaluation.md` with measured numbers.
- **Privacy:** never log image bytes, storage paths, passwords or session tokens.
- **Data:** never commit `data/`, `*.db`, model caches, generated result folders or
  `data/secret_key`.

## Reporting a problem

Open an issue with the command or flow, expected vs actual behaviour, and the relevant
log lines. For security issues, avoid posting exploit details publicly; contact the
maintainer first.
