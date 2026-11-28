"""Worker process: claims queued jobs, runs them, recovers stale jobs, purges expired files."""
import threading
import time
from datetime import UTC, datetime, timedelta

from ..engine.models import device_info
from ..server.config import settings
from ..server.db import db, init_db, utcnow
from ..server.errors import log_event
from ..server.storage import delete_file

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
    cutoff = (datetime.now(UTC) - timedelta(seconds=settings.stale_heartbeat_seconds)).isoformat(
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
        datetime.now(UTC) - timedelta(minutes=settings.job_timeout_minutes)
    ).isoformat(timespec="seconds")
    with db() as conn:
        conn.execute(
            """UPDATE jobs SET status='failed', stage='failed', error_code='timeout',
               error_message='Job exceeded the maximum processing time.', finished_at=?
               WHERE status IN ('processing','evaluating','validating') AND started_at < ?""",
            (utcnow(), cutoff),
        )


def _purge_expired_files() -> None:
    """Retention: accounts purge after retention_days; guest workspaces after 24h."""
    now = datetime.now(UTC)
    account_cutoff = (now - timedelta(days=settings.retention_days)).isoformat(timespec="seconds")
    guest_cutoff = (now - timedelta(hours=settings.guest_retention_hours)).isoformat(timespec="seconds")
    with db() as conn:
        expired = conn.execute(
            """SELECT i.id, i.rel_path FROM images i JOIN users u ON u.id = i.user_id
               WHERE i.kind='original' AND i.created_at < (
                 CASE WHEN u.is_guest=1 THEN ? ELSE ? END)""",
            (guest_cutoff, account_cutoff),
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

        # Expired guest identities: cascades remove their sessions, images, and jobs.
        stale_guests = conn.execute(
            "SELECT id FROM users WHERE is_guest=1 AND created_at < ?", (guest_cutoff,)
        ).fetchall()
        for g in stale_guests:
            rels = [
                x["rel_path"]
                for x in conn.execute("SELECT rel_path FROM images WHERE user_id=?", (g["id"],)).fetchall()
            ]
            conn.execute("DELETE FROM users WHERE id=?", (g["id"],))
            for rel in rels:
                delete_file(rel)
            log_event("guest_purged", user_id=g["id"])


def main() -> None:
    init_db()
    di = device_info()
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
            _run_job_isolated(row["id"])
        except KeyboardInterrupt:
            break
        except Exception as exc:  # noqa: BLE001
            log_event("worker_error", type=type(exc).__name__, detail=str(exc)[:200])
            _stop.wait(2.0)


def _run_job_isolated(job_id: str) -> None:
    """Run one job in a child process with a hard timeout.

    A hung CUDA kernel cannot be interrupted from Python; killing the child
    process is the only reliable recovery. The child also starts with fresh
    GPU state, so one bad job cannot poison the next.
    """
    import subprocess
    import sys

    timeout_s = settings.job_timeout_minutes * 60 + 120
    proc = subprocess.Popen(
        [sys.executable, "-m", "interference.worker.job_runner", job_id],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    log_event("job_started_isolated", job_id=job_id, pid=proc.pid, timeout_s=timeout_s)
    try:
        proc.wait(timeout=timeout_s)
        return  # the child marked the job completed/failed/cancelled in the DB
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    with db() as conn:
        conn.execute(
            """UPDATE jobs SET status='failed', stage='failed', error_code='timeout',
               error_message='Job exceeded the maximum processing time (worker reset).',
               finished_at=? WHERE id=? AND status NOT IN ('completed','failed','cancelled')""",
            (utcnow(), job_id),
        )
    log_event("job_timeout_killed", job_id=job_id)


if __name__ == "__main__":
    main()
