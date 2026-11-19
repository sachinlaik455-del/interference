"""Environment-driven settings. All limits are configurable; defaults are conservative."""
import os
import secrets
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Settings:
    def __init__(self) -> None:
        self.data_dir = Path(os.environ.get("INTERFERENCE_DATA_DIR", _ROOT / "data"))
        self.storage_dir = self.data_dir / "storage"
        self.db_path = self.data_dir / "interference.db"
        self.log_path = self.data_dir / "interference.log"

        self.host = os.environ.get("INTERFERENCE_HOST", "127.0.0.1")
        self.port = _int("INTERFERENCE_PORT", 8734)
        self.secure_cookies = os.environ.get("INTERFERENCE_SECURE_COOKIES", "") == "1"
        # Secret used to sign session-token cookie values; persisted so restarts keep sessions.
        self.secret_key = self._load_secret()

        # Upload limits
        self.max_upload_mb = _int("INTERFERENCE_MAX_UPLOAD_MB", 20)
        self.max_pixels = _int("INTERFERENCE_MAX_PIXELS", 36_000_000)  # ~6000x6000
        self.max_batch_files = _int("INTERFERENCE_MAX_BATCH_FILES", 8)

        # Processing limits
        self.worker_concurrency = _int("INTERFERENCE_WORKER_CONCURRENCY", 1)
        self.job_timeout_minutes = _int("INTERFERENCE_JOB_TIMEOUT_MINUTES", 40)
        self.max_active_jobs_per_user = _int("INTERFERENCE_MAX_ACTIVE_JOBS_PER_USER", 4)
        self.stale_heartbeat_seconds = _int("INTERFERENCE_STALE_HEARTBEAT_SECONDS", 120)

        # Retention (originals + outputs + reports are purged after this many days)
        self.retention_days = _int("INTERFERENCE_RETENTION_DAYS", 30)

        # Rate limits: (max_events, window_seconds)
        self.rate_register = (5, 3600)
        self.rate_login = (10, 300)
        self.rate_upload = (24, 300)
        self.rate_jobs = (24, 300)

        # Free-plan quotas (server-enforced; Pro/Business are planned, not implemented)
        self.free_monthly_jobs = _int("INTERFERENCE_FREE_MONTHLY_JOBS", 30)
        self.free_storage_mb = _int("INTERFERENCE_FREE_STORAGE_MB", 500)

        # Guest (no-account) protection: tighter limits and short automatic deletion.
        self.guest_retention_hours = _int("INTERFERENCE_GUEST_RETENTION_HOURS", 24)
        self.guest_max_files = _int("INTERFERENCE_GUEST_MAX_FILES", 2)
        self.guest_storage_mb = _int("INTERFERENCE_GUEST_STORAGE_MB", 100)
        self.guest_uploads_per_day = _int("INTERFERENCE_GUEST_UPLOADS_PER_DAY", 6)
        self.guest_active_jobs = _int("INTERFERENCE_GUEST_ACTIVE_JOBS", 2)
        self.rate_guest_create = (6, 3600)

        # Engine defaults. SD-2.x repos were removed from Hugging Face (verified 2026-11);
        # stable-diffusion-v1-5 is the community re-host of the exact checkpoint the
        # PhotoGuard reference notebooks used (runwayml/stable-diffusion-v1-5).
        self.sd_model_id = os.environ.get(
            "INTERFERENCE_SD_MODEL", "stable-diffusion-v1-5/stable-diffusion-v1-5"
        )
        self.attack_resolution = _int("INTERFERENCE_ATTACK_RESOLUTION", 512)

        self.session_ttl_hours = _int("INTERFERENCE_SESSION_TTL_HOURS", 24 * 14)

    def _load_secret(self) -> str:
        env = os.environ.get("INTERFERENCE_SECRET_KEY")
        if env:
            return env
        path = self.data_dir / "secret_key"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if path.exists():
            return path.read_text().strip()
        key = secrets.token_hex(32)
        path.write_text(key)
        return key


settings = Settings()
