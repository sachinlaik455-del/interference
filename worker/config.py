"""Worker configuration from environment."""
import os


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Config:
    def __init__(self) -> None:
        self.database_url = os.environ.get(
            "DATABASE_URL", "postgres://imagecard:imagecard@127.0.0.1:5433/imagecard"
        )
        self.s3_endpoint = os.environ.get("S3_ENDPOINT", "127.0.0.1:9000")
        self.s3_bucket = os.environ.get("S3_BUCKET", "imagecard-private")
        self.s3_access_key = os.environ.get("S3_ACCESS_KEY", "S3RVER")
        self.s3_secret_key = os.environ.get("S3_SECRET_KEY", "S3RVER")
        self.s3_secure = os.environ.get("S3_SECURE", "") == "1"
        self.sd_model_id = os.environ.get("SD_MODEL", "stable-diffusion-v1-5/stable-diffusion-v1-5")
        self.attack_resolution = _int("ATTACK_RESOLUTION", 512)
        self.job_timeout_minutes = _int("JOB_TIMEOUT_MINUTES", 40)
        self.max_seconds_per_iter = _int("MAX_SECONDS_PER_ITER", 2.5)
        self.retention_days = _int("RETENTION_DAYS", 30)
        self.guest_retention_hours = _int("GUEST_RETENTION_HOURS", 24)
        self.heartbeat_seconds = _int("HEARTBEAT_SECONDS", 10)
        self.stale_seconds = _int("STALE_SECONDS", 120)
