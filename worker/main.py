"""Image Card worker: claims jobs from PostgreSQL, runs the validated engine.

Reuses interference.engine (the PhotoGuard-method reimplementation) directly.
Job state transitions go through the shared database; images flow through
S3-compatible storage. Cancellation, heartbeats, stale recovery, budgets, and
retention mirror the legacy worker's verified behavior.
"""
import io
import json
import logging
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pg8000.native
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from interference.engine import ALGORITHM_VERSION  # noqa: E402
from interference.engine.encoder_attack import EngineError, protect_image  # noqa: E402
from interference.engine.metrics import compute_quality_metrics  # noqa: E402
from interference.engine.models import registry  # noqa: E402
from interference.engine.profiles import PROFILES  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import Config  # noqa: E402
from storage import ObjectStore  # noqa: E402

log = logging.getLogger("worker")

cfg = Config()
store = ObjectStore(cfg)
con = None
_stop = threading.Event()

ALGORITHM_VERSION = ALGORITHM_VERSION

ACTIVE = ("queued", "validating", "processing", "evaluating")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Cancelled(Exception):
    pass


def cancelled(job_id: str) -> bool:
    row = con.run(
        "SELECT status FROM jobs WHERE id = :id", id=job_id
    )
    return bool(row and row[0][0] in ("cancelling", "cancelled"))


def set_job(job_id: str, **fields) -> None:
    keys = list(fields.keys())
    sets = ", ".join(f"{k} = :{k}" for k in keys)
    params = dict(fields)
    params["id"] = job_id
    con.run(f"UPDATE jobs SET {sets} WHERE id = :id", **params)


def claim_job() -> dict | None:
    row = con.run(
        """
        UPDATE jobs SET status = 'validating', stage = 'validating', started_at = now(),
               claimed_at = now(), heartbeat_at = now(), attempts = attempts + 1
        WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING id, image_id, profile, seed, user_id
        """
    )
    if not row:
        return None
    r = row[0]
    return {"id": r[0], "image_id": r[1], "profile": r[2], "seed": r[3], "user_id": r[4]}


def download_image(object_key: str) -> bytes:
    data = store.get_bytes(object_key)
    return data


def upload_bytes(object_key: str, data: bytes) -> None:
    store.put_bytes(object_key, data)


def run_pipeline(job: dict) -> None:
    job_id = job["id"]
    set_job(job_id, status="validating", stage="validating")

    original_bytes = download_image_for(job)
    try:
        image, meta = load_validated(original_bytes)
    except Exception as exc:  # corrupted original
        fail_job(job_id, "engine_error", f"Stored original failed validation: {exc}")
        return
    set_job(job_id, status="processing", stage="processing", heartbeat_at=utcnow())

    profile = PROFILES[job["profile"]]
    cancel = lambda: cancelled(job_id)  # noqa: E731

    def progress(fraction: float) -> None:
        set_job(job_id, progress=round(fraction, 4), heartbeat_at=utcnow())

    out_image, stats = protect_image(
        image, registry.vae(), profile, int(job["seed"]), device=registry.device,
        cancel_check=cancel, progress_cb=progress,
    )
    if cancelled(job_id):
        raise Cancelled()

    set_job(job_id, status="evaluating", stage="evaluating", progress=1.0, heartbeat_at=utcnow())
    import io as _io

    buf = _io.BytesIO()
    out_image.save(buf, format="PNG")
    out_bytes = buf.getvalue()

    import hashlib

    out_key = f"{job['user_id']}/{job_id}-protected.png"
    upload_bytes(out_key, out_bytes)
    out_arr = np.asarray(out_image, dtype=np.uint8)
    in_arr = np.asarray(image, dtype=np.uint8)
    metrics = compute_quality_metrics(in_arr, out_arr, registry.lpips_fn(), device=registry.device)
    metrics["attack_stats"] = stats
    metrics["output_format"] = "PNG"
    metrics["output_sha256"] = hashlib.sha256(out_bytes).hexdigest()
    metrics["original_sha256"] = hashlib.sha256(original_bytes).hexdigest()
    metrics["output_size_bytes"] = len(out_bytes)

    import uuid as _uuid

    out_id = str(_uuid.uuid4())
    display = get_display_name(job["image_id"])
    con.run(
        """
        INSERT INTO images (id, user_id, kind, display_name, object_key, sha256, size_bytes,
                            width, height, format)
        VALUES (:id, :user_id, 'protected', :display_name || ' (protected)', :key, :sha,
                :size, :w, :h, 'PNG')
        """,
        id=out_id, user_id=job["user_id"], display_name=display,
        key=out_key, sha=metrics["output_sha256"], size=len(out_bytes),
        w=out_image.width, h=out_image.height,
    )
    con.run(
        """
        UPDATE jobs SET status='completed', stage='completed', progress=1.0,
               output_image_id=:out_id, metrics_json=:metrics,
               config_json=:config, algorithm_version=:alg, finished_at=now(), heartbeat_at=now()
        WHERE id=:id
        """,
        out_id=out_id, metrics=json.dumps(metrics),
        config=json.dumps({
            "method": profile.method, "eps_linf_pm1": profile.eps,
            "iters": profile.iters, "step_size": profile.step_size,
            "attack_resolution": profile.attack_res, "seed": int(job["seed"]),
            "attack_stats": stats,
        }),
        alg=ALGORITHM_VERSION, id=job_id,
    )
    log.info("job completed", extra={"job_id": job_id, "seconds": stats["elapsed_seconds"]})


def load_validated(data: bytes):
    from interference.engine import load_validated

    max_pixels = 36_000_000
    return load_validated(data, max_pixels)


def download_image_for(job: dict) -> bytes:
    key = get_object_key(job["image_id"])
    return download_image(key)


def get_object_key(image_id: str) -> str:
    row = con.run("SELECT object_key FROM images WHERE id = :id", id=image_id)
    return row[0][0]


def get_display_name(image_id: str) -> str:
    row = con.run("SELECT display_name FROM images WHERE id = :id", id=image_id)
    return row[0][0]


def fail_job(job_id: str, code: str, message: str) -> None:
    set_job(job_id, status="failed", stage="failed", error_code=code,
            error_message=message, finished_at=utcnow())
    log.warning("job failed", extra={"job_id": job_id, "code": code})


def run_job(job: dict) -> None:
    job_id = job["id"]
    try:
        run_pipeline(job)
    except Cancelled:
        set_job(job_id, status="cancelled", stage="cancelled", error_code="cancelled",
                error_message="Cancelled by user.", finished_at=utcnow())
    except EngineError as exc:
        fail_job(job_id, "engine_error", str(exc))
    except Exception as exc:  # noqa: BLE001
        msg = type(exc).__name__
        detail = str(exc)[:180]
        if detail and "/" not in detail and "\\" not in detail:
            msg += f": {detail}"
        fail_job(job_id, "processing_error", msg)
    finally:
        if job["profile"] in ("balanced", "strong", "research"):
            pass  # VAE stays cached; pipeline-only profiles unload in models


class _State:
    job_id: str | None = None


main_state = _State()


def heartbeat_loop() -> None:
    while not _stop.is_set():
        try:
            current = main_state.job_id
            if current:
                set_job(current, heartbeat_at=utcnow())
        except Exception:
            pass
        _stop.wait(cfg.heartbeat_seconds)


def recover_stale() -> None:
    cutoff = utcnow() - timedelta(seconds=cfg.stale_seconds)
    rows = con.run(
        """
        SELECT id, attempts FROM jobs WHERE status IN ('validating','processing','evaluating')
        AND heartbeat_at < CAST(:cutoff AS timestamptz)
        """,
        cutoff=cutoff,
    )
    for job_id, attempts in rows:
        if attempts >= 3:
            fail_job(job_id, "worker_lost", "Processing worker stopped responding.")
        else:
            set_job(job_id, status="queued", stage="queued", claimed_at=None)
        log.warning("stale job recovered", extra={"job_id": job_id})


def enforce_timeouts() -> None:
    cutoff = utcnow() - timedelta(minutes=cfg.job_timeout_minutes)
    con.run(
        """
        UPDATE jobs SET status='failed', stage='failed', error_code='timeout',
               error_message='Job exceeded the maximum processing time.', finished_at=now()
        WHERE status IN ('processing','evaluating','validating') AND started_at < CAST(:cutoff AS timestamptz)
        """,
        cutoff=cutoff,
    )


def purge_expired() -> None:
    cutoff_guest = utcnow() - timedelta(hours=cfg.guest_retention_hours)
    cutoff_account = utcnow() - timedelta(days=cfg.retention_days)
    rows = con.run(
        """
        SELECT i.id, i.object_key, o.id AS out_id, o.object_key AS out_key
        FROM images i
        JOIN users u ON u.id = i.user_id
        LEFT JOIN jobs j ON j.image_id = i.id
        LEFT JOIN images o ON o.id = j.output_image_id
        WHERE i.kind='original' AND i.created_at <
              (CASE WHEN u.is_guest THEN CAST(:guest AS timestamptz) ELSE CAST(:account AS timestamptz) END)
        """,
        guest=cutoff_guest, account=cutoff_account,
    )
    seen_original = set()
    for image_id, key, out_id, out_key in rows:
        if image_id in seen_original:
            continue
        seen_original.add(image_id)
        con.run("DELETE FROM images WHERE id = :id OR id = :out_id", id=image_id, out_id=out_id)
        store.delete(key)
        if out_key:
            store.delete(out_key)
        log.info("retention purged", extra={"image_id": image_id})

    # Expired guest identities: cascades remove sessions, images, jobs.
    guests = con.run(
        "SELECT id FROM users WHERE is_guest AND created_at < CAST(:cutoff AS timestamptz)", cutoff=cutoff_guest
    )
    for (user_id,) in guests:
        keys = con.run("SELECT object_key FROM images WHERE user_id = :id", id=user_id)
        con.run("DELETE FROM users WHERE id = :id", id=user_id)
        for (k,) in keys:
            store.delete(k)
        log.info("guest purged", extra={"user_id": user_id})


def main() -> None:
    global con
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    con = _connect_dsn()
    log.info("worker started")
    t = threading.Thread(target=heartbeat_loop, daemon=True)
    t.start()
    last_cleanup = 0.0
    while not _stop.is_set():
        try:
            recover_stale()
            enforce_timeouts()
            if time.monotonic() - last_cleanup > 3600:
                purge_expired()
                last_cleanup = time.monotonic()
            job = claim_job()
            if job is None:
                _stop.wait(1.0)
                continue
            main_state.job_id = job["id"]
            run_job(job)
            main_state.job_id = None
        except KeyboardInterrupt:
            break
        except Exception as exc:  # noqa: BLE001
            log.error(f"worker error: {type(exc).__name__}: {str(exc)[:180]}")
            _stop.wait(2.0)


def _connect_dsn():
    # Parse postgres://user:pass@host:port/db into pg8000 connection params.
    from urllib.parse import urlparse

    parsed = urlparse(cfg.database_url)
    return pg8000.native.Connection(
        user=parsed.username or "imagecard",
        password=parsed.password or "imagecard",
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 5433,
        database=parsed.path.lstrip("/") or "imagecard",
        timeout=30,
    )


if __name__ == "__main__":
    main()
