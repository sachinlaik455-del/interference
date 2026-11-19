# Architecture

## Overview

Three processes, one SQLite database, one private file store:

```
Browser (React SPA, static files served by the API process)
   │  fetch /api/* (same-origin, cookie session)
   ▼
API server (FastAPI, uvicorn)  ──►  SQLite (WAL)  ──►  data/storage/<user_id>/<uuid>
   ▲                                        │
   │ writes progress/results                │ claims queued jobs (status transitions)
Worker (separate process, owns the GPU) ◄───┘
```

The API never touches PyTorch. The worker never handles HTTP. Long GPU optimization happens
entirely in the worker; the browser polls real job state (`GET /api/jobs/{id}`) — no request is
held open, and the progress percentage comes from actual optimizer iterations.

## Components

### Engine (`interference/engine/`)

Pure Python, no web imports. Owns:

- `preprocess.py` — file-signature detection (JPEG/PNG/WebP magic bytes), PIL integrity
  verification, decompression-bomb and dimension limits, EXIF orientation, alpha flattening,
  color-profile detection.
- `encoder_attack.py` — the PhotoGuard encoder attack (PGD against the VAE encoder latent,
  L∞ projection). See `protection-method.md`.
- `diffusion_attack.py` — experimental full-UNet attack, VRAM-gated off on small GPUs.
- `profiles.py` — named configurations with real parameter differences (eps, iterations,
  attack resolution). No decorative sliders.
- `metrics.py` — PSNR, SSIM, LPIPS, perturbation statistics. These measure fidelity only.
- `models.py` — model registry for the worker process: VAE (encoder attack), full pipeline
  (diffusion attack + evaluation), LPIPS. Loads lazily; the pipeline unloads between jobs.

### API server (`interference/server/`)

- `app.py` — factory, error handlers, request IDs, narrow CORS (off by default), static SPA
  mount, `/api/health` (database + storage probe + worker heartbeat + queue depth).
- `auth.py` — scrypt password hashing, HMAC-signed session cookie backed by a session table,
  CSRF header check on mutations, ownership guards. Email-based password reset is not
  implemented (no mail infrastructure); password change and account deletion are.
- `routes_images.py` — multipart upload with signature/integrity/pixel/size/quota checks,
  ownership-scoped content endpoints, cascading delete of image + outputs + jobs.
- `routes_jobs.py` — job creation (duplicate-active-job guard, monthly quota, active-job cap),
  status/history with filters/search/sort/pagination, cancel, retry, JSON report, stats.
- `ratelimit.py` — sliding-window limits on register/login/upload/job creation.
- `storage.py` — generated storage keys (`<user_id>/<uuid>`), path-traversal-safe resolution,
  per-user byte accounting.

### Worker (`interference/worker/`)

- Claims queued jobs (oldest first), enforces bounded concurrency (default 1 — one GPU).
- Stages: `validating` → `processing` → `evaluating` → `completed`; plus `failed`,
  `cancelling`, `cancelled`. Progress is written from real optimizer iterations.
- Cancellation is cooperative: the engine checks a DB flag every 20 iterations.
- Heartbeat every 20 s into `worker_status`; on startup, jobs claimed by a dead worker
  (heartbeat older than 120 s) are requeued up to 3 attempts, then marked `worker_lost`.
- Per-job wall-clock timeout (default 40 min).
- Retention: originals older than the window (default 30 days) are purged with their outputs
  and job records.

### Database

SQLite in WAL mode with foreign keys. Tables: `users`, `sessions`, `images` (originals and
protected outputs, distinguished by `kind`), `jobs`, `worker_status`. Timestamps are UTC ISO
strings. Deletion cascades are enforced in schema.

### Frontend (`frontend/`, React + Vite + TypeScript)

- Landing page with honest positioning, threat-model comparison table, limitations, FAQ.
- Workspace: drag-and-drop upload with client-side signature pre-checks, profile selection,
  real job progress, and the comparison viewer.
- Comparison viewer: canvas-based synchronized zoom/pan (wheel, drag, keyboard-independent
  buttons), fit/100% zoom, slider and side-by-side modes, and a delta loupe that samples the
  real per-pixel difference between the two decoded images under the cursor.
- History with search/filter/sort/pagination and deletion; settings with password change and
  account deletion.
- Design system in `src/styles/tokens.css` (single source for every color/font), restrained
  graphite surfaces with one teal accent.

## Data flow of a protection job

1. `POST /api/images` — signatures + integrity + quotas validated; bytes stored under a
   generated key; row in `images`.
2. `POST /api/jobs` — ownership, duplicate, active-cap, monthly-quota checks; seed generated
   server-side; row in `jobs` (`queued`).
3. Worker claims the job, re-validates the stored file, runs the attack with progress/cancel
   callbacks, saves the output as a new `images` row (`kind='protected'`, PNG), computes
   metrics, writes `metrics_json`/`config_json`, sets `completed`.
4. Browser polls `GET /api/jobs/{id}`; renders the viewer from the two content endpoints;
   downloads the output or the JSON report.

## Failure semantics

- Engine error → `failed` with a sanitized `error_code`/`error_message` (no stack traces, no
  storage paths).
- Worker death → heartbeat goes stale → job requeued (≤3 attempts) or `worker_lost`.
- Timeout → `failed` with `timeout`.
- Missing output file on a completed job → the UI says so and offers retry; nothing is faked.
