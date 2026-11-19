"""Worker process: claims queued jobs, runs them, recovers stale jobs, purges expired files."""
import threading
import time
from datetime import datetime, timedelta, timezone

from ..engine.models import device_info, registry
from ..server.config import settings
from ..server.db import db, init_db, utcnow
from ..server.errors import log_event
from ..server.storage import delete_file
from .pipeline import run_job

_stop = threading.Event()


def _heartbeat_loop() -> None:
    while not _stop.is_set():
        try:
            di = device_info()
            with db() as conn:
                conn.execute(
                    """INSERT INTO worker_status (id, heartbeat_at, device, vram_free_gb, diffusion_available)
                       VALUES (1,?,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET heartbeat_at=excluded.heartbeat_at,
                         device=excluded.device, vram_free_gb=excluded.vram_free_gb,
                         diffusion_available=excluded.diffusion_available""",
                    (
                        1, utcnow(), di.device, round(di.vram_free_gb, 2),
                        1 if (di.cuda_available and di.vram_free_gb >= 10.0) else 0,
                    ),
                )
        except Exception:
            pass
        _stop.wait(20)


def _recover_stale_jobs() -> None:
    """Jobs claimed by a dead worker go back to the queue; repeated failures stop retrying."""
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=settings.stale_heartbeat_seconds)).isoformat(
        timespec="seconds"
    )
    with db() as conn:
        rows = conn.execute(
            """SELECT id, attempts FROM jobs WHERE status IN ('validating','processing','evaluating')
               AND heartbeat_at < ?""",
            (cutoff,),
        ).fetchall()
        for r in rows:
            if r["attempts"] >= 3:
                conn.execute(
                    """UPDATE jobs SET status='failed', stage='failed', error_code='worker_lost',
                       error_message='Processing worker stopped responding.', finished_at=? WHERE id=?""",
                    (utcnow(), r["id"]),
                )
            else:
                conn.execute(
                    """UPDATE jobs SET status='queued', stage='queued', claimed_at=NULL,
                       error_code=NULL, error_message=NULL WHERE id=?""",
                    (r["id"],),
                )
            log_event("job_recovered", job_id=r["id"])


def _enforce_timeouts() -> None:
    cutoff = (
        datetime.now(timezone.utc) - timedelta(minutes=settings.job_timeout_minutes)
    ).isoformat(timespec="seconds")
    with db() as conn:
        conn.execute(
            """UPDATE jobs SET status='failed', stage='failed', error_code='timeout',
               error_message='Job exceeded the maximum processing time.', finished_at=?
               WHERE status IN ('processing','evaluating','validating') AND started_at < ?""",
            (utcnow(), cutoff),
        )


def _purge_expired_files() -> None:
    """Retention: originals, outputs, and job records past the window are removed."""
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=settings.retention_days)
    ).isoformat(timespec="seconds")
    with db() as conn:
        expired = conn.execute(
            "SELECT id, rel_path FROM images WHERE created_at < ? AND kind='original'", (cutoff,)
        ).fetchall()
        for r in expired:
            rels = [
                x["rel_path"]
                for x in conn.execute(
                    """SELECT rel_path FROM images WHERE id=? OR id IN
                       (SELECT output_image_id FROM jobs WHERE image_id=?)""",
                    (r["id"], r["id"]),
                ).fetchall()
            ]
            # Output rows are not cascaded by jobs; delete them explicitly.
            conn.execute(
                "DELETE FROM images WHERE id=? OR id IN (SELECT output_image_id FROM jobs WHERE image_id=?)",
                (r["id"], r["id"]),
            )
            conn.execute("DELETE FROM jobs WHERE image_id=?", (r["id"],))
            for rel in rels:
                delete_file(rel)
            log_event("retention_purged", image_id=r["id"])


def main() -> None:
    init_db()
    di = registry.device
    log_event("worker_started", device=di.device, cuda=di.cuda_available,
              vram_free_gb=round(di.vram_free_gb, 2))
    t = threading.Thread(target=_heartbeat_loop, daemon=True)
    t.start()

    last_cleanup = 0.0
    while not _stop.is_set():
        try:
            _recover_stale_jobs()
            _enforce_timeouts()
            if time.monotonic() - last_cleanup > 3600:
                _purge_expired_files()
                last_cleanup = time.monotonic()

            with db() as conn:
                row = conn.execute(
                    """SELECT id FROM jobs WHERE status='queued'
                       ORDER BY created_at LIMIT 1"""
                ).fetchone()
            if row is None:
                _stop.wait(1.0)
                continue
            run_job(row["id"])
        except KeyboardInterrupt:
            break
        except Exception as exc:  # noqa: BLE001
            log_event("worker_error", type=type(exc).__name__, detail=str(exc)[:200])
            _stop.wait(2.0)


if __name__ == "__main__":
    main()
