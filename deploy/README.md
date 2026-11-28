# Production deployment — single VPS, systemd, Caddy (auto-HTTPS)

The simplest suitable infrastructure for this stack (FastAPI API + GPU worker + built SPA).
One Linux VPS with an NVIDIA GPU, one domain pointed at it, ~30 minutes.

## Prerequisites (things only you can provide)

1. A VPS with an NVIDIA GPU and current drivers (e.g., Hetzner GPU box, RunPod, Lambda —
   ≥8 GB VRAM recommended; the product runs on 6 GB with the checkpointed engine).
2. A domain (e.g., `imagecard.app`) with an A record pointing at the VPS IP.
3. A GitHub token with read access to the private repo, or an SSH deploy key.

## Steps

```bash
# 1. Server prep (Ubuntu 24.04)
sudo apt update && sudo apt install -y python3.12-venv nodejs npm caddy git
sudo useradd -r -m -d /srv/image-card imagecard

# 2. Code
sudo -u imagecard git clone git@github.com:sachinlaik455-del/interference.git /srv/image-card/app

# 3. Python env + frontend build
cd /srv/image-card/app
sudo -u imagecard python3.12 -m venv .venv
sudo -u imagecard .venv/bin/pip install -r requirements.txt
sudo -u imagecard npm --prefix frontend ci
sudo -u imagecard npm --prefix frontend run build     # or use the committed dist/

# 4. Environment + secrets
sudo -u imagecard cp .env.example .env      # then fill every value; chmod 600 .env
#   INTERFERENCE_SECRET_KEY: python3 -c "import secrets; print(secrets.token_hex(32))"
#   The first worker run downloads the SD-1.5 model (~2.5 GB) into the HF cache —
#   do it once as the service user:
sudo -u imagecard HF_HUB_OFFLINE=0 .venv/bin/python -c \
  "from diffusers import StableDiffusionPipeline as P; P.from_pretrained('stable-diffusion-v1-5/stable-diffusion-v1-5', variant='fp16')"

# 5. Services
sudo cp deploy/image-card-api.service deploy/image-card-worker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now image-card-api image-card-worker

# 6. HTTPS + domain
sudo cp deploy/Caddyfile /etc/caddy/Caddyfile   # replace YOUR_DOMAIN first
sudo systemctl reload caddy                     # Caddy obtains certificates automatically

# 7. Post-deploy checks (see below)
```

## Post-deploy verification (all must pass before announcing launch)

```bash
curl -sI https://YOUR_DOMAIN/ | head -3                  # 200 + valid TLS
curl -s https://YOUR_DOMAIN/api/health | jq .checks      # database/storage true
curl -s https://YOUR_DOMAIN/robots.txt                   # present
curl -sI https://YOUR_DOMAIN/og.png                      # 200 image/png
# Browser (fresh session / private window):
#   upload -> Protect Image -> wait -> compare -> download; verify downloaded
#   file hash matches the report sha256. Then delete, verify 404.
```

## Operations

- **Logs:** `journalctl -u image-card-api -u image-card-worker` (structured JSON events also
  land in `INTERFERENCE_DATA_DIR/interference.log`).
- **Backups:** stop-safe copy of the data dir daily —
  `0 4 * * * tar -czf /backups/image-card-$(date +\%F).tgz -C /srv/image-card data`
  (database + storage + secret key must be backed up together). Retain 14 days.
- **Error monitoring:** JSON logs ship to journald; wire a journald → alerting forwarder
  (e.g., Grafana Alloy) if you want paging. No analytics/trackers are included by design.
- **Updates:** `git pull`, `npm --prefix frontend run build`, restart both services.
- **Secrets:** `.env` is chmod 600, git-ignored, and never committed. Rotate
  `INTERFERENCE_SECRET_KEY` only if you accept invalidating all sessions.

## Sitemap/domain

After DNS is live: replace `YOUR_DOMAIN` in `frontend/public/sitemap.xml` and uncomment the
Sitemap line in `frontend/public/robots.txt`, rebuild, restart.
