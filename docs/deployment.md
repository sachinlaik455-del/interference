# Deployment

Production artifacts live in `deploy/` (Caddyfile, systemd units, step-by-step
VPS guide with post-deploy checks): see [`deploy/README.md`](deploy/README.md).
Configuration template: `.env.example`.

## Local (what we verify)

```bash
npm --prefix frontend run build
.venv/Scripts/python run.py            # serves API + built SPA on 127.0.0.1:8734, worker alongside
```

Environment variables (all optional; defaults in `interference/server/config.py`):

| Variable | Default | Purpose |
|---|---|---|
| `INTERFERENCE_DATA_DIR` | `./data` | database, storage, logs, secret key |
| `INTERFERENCE_HOST` / `INTERFERENCE_PORT` | 127.0.0.1 / 8734 | bind address |
| `INTERFERENCE_SECRET_KEY` | generated file | session cookie signing |
| `INTERFERENCE_SECURE_COOKIES` | off | set `1` behind HTTPS |
| `INTERFERENCE_ALLOWED_ORIGINS` | empty | narrow CORS allow-list if the SPA is served separately |
| `INTERFERENCE_MAX_UPLOAD_MB` | 20 | per-file cap |
| `INTERFERENCE_MAX_PIXELS` | 36000000 | decompression-bomb bound |
| `INTERFERENCE_MAX_BATCH_FILES` | 8 | per-upload batch cap |
| `INTERFERENCE_JOB_TIMEOUT_MINUTES` | 40 | per-job wall clock |
| `INTERFERENCE_MAX_ACTIVE_JOBS_PER_USER` | 4 | queue-abuse bound |
| `INTERFERENCE_FREE_MONTHLY_JOBS` | 30 | free-plan monthly quota |
| `INTERFERENCE_FREE_STORAGE_MB` | 500 | free-plan storage quota |
| `INTERFERENCE_RETENTION_DAYS` | 30 | automatic purge window |
| `INTERFERENCE_WORKER_CONCURRENCY` | 1 | claimed-job concurrency (GPU-bound) |
| `INTERFERENCE_SD_MODEL` | stable-diffusion-v1-5/stable-diffusion-v1-5 | surrogate model |

## Production shape (single node)

- Frontend: `frontend/dist` static files behind any web server (the API also serves them).
- API: `uvicorn interference.server.app:create_app --factory` behind a TLS-terminating reverse
  proxy; set `INTERFERENCE_SECURE_COOKIES=1`.
- Worker: `python -m interference.worker.main` as a service on the GPU host; keep one worker
  process per GPU.
- Persistence: SQLite file on durable disk; `data/storage/` on the same or a mounted volume.
  For multi-node, replace `server/storage.py` with an object-store adapter (the interface is
  five functions) and move SQLite to a managed database.

## Process supervision

- The worker is designed to be killed and restarted: claimed jobs with stale heartbeats are
  requeued automatically (≤ 3 attempts), then marked `worker_lost`. Retention sweeps run hourly.
- `/api/health` returns 503 when the database or storage probe fails; it reports worker
  heartbeat staleness and queue depth for load-balancer or cron checks.

## Backups

Everything except the HF model cache lives under `INTERFERENCE_DATA_DIR`. Back up that
directory (database + storage + secret key together — sessions break if the secret changes).
