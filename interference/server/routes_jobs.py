"""Job creation, status, history, cancellation, retry, reports, and usage stats."""
import json
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ..engine import ALGORITHM_VERSION
from ..engine.profiles import DIFFUSION_PROFILE, public_profiles
from .auth import check_csrf, get_current_user, require_same_user
from .config import settings
from .db import db, utcnow
from .errors import ApiError, log_event
from .ratelimit import enforce

router = APIRouter(prefix="/api", tags=["jobs"])

ACTIVE_STATUSES = ("queued", "validating", "processing", "evaluating", "cancelling")
TERMINAL_OK = ("completed", "cancelled", "failed")


class JobCreate(BaseModel):
    image_id: str
    profile: str = Field(min_length=1, max_length=32)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


def _job_row(job_id: str, user: dict) -> dict:
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Job not found.")
    require_same_user(user, row["user_id"])
    return dict(row)


def _image_summary(image_id: str | None) -> dict | None:
    if not image_id:
        return None
    with db() as conn:
        row = conn.execute(
            "SELECT id, display_name, width, height, format, size_bytes, sha256, created_at FROM images WHERE id=?",
            (image_id,),
        ).fetchone()
    return dict(row) if row else None


def _job_payload(job: dict, include_metrics: bool = True) -> dict:
    out = {
        "id": job["id"],
        "status": job["status"],
        "stage": job["stage"],
        "progress": job["progress"],
        "profile": job["profile"],
        "method": job["method"],
        "seed": job["seed"],
        "algorithm_version": job["algorithm_version"],
        "model_id": job["model_id"],
        "batch_id": job["batch_id"],
        "error_code": job["error_code"],
        "error_message": job["error_message"],
        "created_at": job["created_at"],
        "started_at": job["started_at"],
        "finished_at": job["finished_at"],
        "image": _image_summary(job["image_id"]),
        "output": _image_summary(job["output_image_id"]) if job["status"] == "completed" else None,
    }
    if job["status"] == "queued":
        with db() as conn:
            out["queue_position"] = conn.execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE status='queued' AND created_at < ?",
                (job["created_at"],),
            ).fetchone()["n"] + 1
    if include_metrics and job["metrics_json"]:
        out["metrics"] = json.loads(job["metrics_json"])
    return out


@router.post("/jobs", status_code=201)
def create_job(body: JobCreate, request: Request, user: dict = Depends(get_current_user)):
    check_csrf(request)
    enforce(request, "jobs", settings.rate_jobs, by_user=user["id"])

    profile_names = [p["name"] for p in public_profiles()] + ["diffusion"]
    if body.profile not in profile_names:
        raise ApiError(422, "unknown_profile", "Unknown protection profile.")

    profile = body.profile
    seed = body.seed if body.seed is not None else secrets.randbits(31)
    job_id = uuid.uuid4().hex
    method = "diffusion_attack" if profile == "diffusion" else "encoder_attack"

    # Checks and insert share one transaction: concurrent requests cannot both
    # pass the caps against stale counts (SQLite serializes writers).
    with db() as conn:
        image = conn.execute("SELECT * FROM images WHERE id=?", (body.image_id,)).fetchone()
        if image is None:
            raise ApiError(404, "not_found", "Image not found.")
        require_same_user(user, image["user_id"])

        active_cap = settings.guest_active_jobs if user["is_guest"] else settings.max_active_jobs_per_user
        active = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE user_id=? AND status IN (?,?,?,?)",
            (user["id"], *ACTIVE_STATUSES[:4]),
        ).fetchone()["n"]
        if active >= active_cap:
            raise ApiError(
                429, "active_job_limit",
                f"At most {active_cap} jobs can be queued or running at once.",
            )

        duplicate = conn.execute(
            "SELECT id FROM jobs WHERE image_id=? AND profile=? AND status IN (?,?,?,?)",
            (body.image_id, body.profile, *ACTIVE_STATUSES[:4]),
        ).fetchone()
        if duplicate:
            raise ApiError(409, "duplicate_job", "A job for this image and profile is already running.")

        if user["is_guest"]:
            from .routes_images import _day_ago

            day_jobs = conn.execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE user_id=? AND created_at >= ?",
                (user["id"], _day_ago()),
            ).fetchone()["n"]
            if day_jobs >= settings.guest_uploads_per_day:
                raise ApiError(
                    403, "guest_daily_limit",
                    f"Guest limit: {settings.guest_uploads_per_day} protections per day. "
                    "Create a free account for a larger allowance.",
                )
        else:
            month_start = datetime.now(UTC).strftime("%Y-%m-01T00:00:00")
            monthly = conn.execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE user_id=? AND created_at >= ?",
                (user["id"], month_start),
            ).fetchone()["n"]
            if monthly >= settings.free_monthly_jobs:
                raise ApiError(
                    403, "monthly_quota",
                    f"Free plan covers {settings.free_monthly_jobs} jobs per month. Quota reached.",
                )

        conn.execute(
            """INSERT INTO jobs (id, user_id, image_id, batch_id, profile, method, seed, status,
               stage, progress, algorithm_version, model_id, config_json, attempts, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                job_id, user["id"], body.image_id, None, profile,
                method,
                seed, "queued", "queued", 0.0, ALGORITHM_VERSION, settings.sd_model_id,
                None, 0, utcnow(),
            ),
        )
    log_event("job_created", job_id=job_id, profile=profile)
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return _job_payload(dict(row), include_metrics=False)


@router.get("/jobs")
def list_jobs(
    user: dict = Depends(get_current_user),
    status: str = "",
    q: str = "",
    image_id: str = "",
    sort: str = "newest",
    limit: int = 20,
    offset: int = 0,
):
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    where = "j.user_id=?"
    params: list = [user["id"]]
    if status:
        where += " AND j.status=?"
        params.append(status)
    if q:
        where += " AND i.display_name LIKE ?"
        params.append(f"%{q[:100]}%")
    if image_id:
        where += " AND j.image_id=?"
        params.append(image_id)
    order = "j.created_at DESC" if sort != "oldest" else "j.created_at ASC"
    with db() as conn:
        rows = conn.execute(
            f"""SELECT j.*, COUNT(*) OVER () AS total, i.display_name
                FROM jobs j JOIN images i ON i.id = j.image_id
                WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?""",
            (*params, limit, offset),
        ).fetchall()
    total = rows[0]["total"] if rows else 0
    payloads = []
    for r in rows:
        d = dict(r)
        d["image"] = {"display_name": r["display_name"]}
        payloads.append(_job_payload(d, include_metrics=False))
    return {"total": total, "jobs": payloads}


@router.get("/jobs/{job_id}")
def job_status(job_id: str, user: dict = Depends(get_current_user)):
    return _job_payload(_job_row(job_id, user))


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, request: Request, user: dict = Depends(get_current_user)):
    check_csrf(request)
    job = _job_row(job_id, user)
    if job["status"] in TERMINAL_OK:
        raise ApiError(409, "already_finished", f"Job already {job['status']}.")
    # Guarded update: if the worker claims the job between our read and write,
    # the 'queued'->'cancelled' transition no longer applies (rowcount 0).
    if job["status"] == "queued":
        with db() as conn:
            cur = conn.execute(
                "UPDATE jobs SET status='cancelled', stage='cancelled', finished_at=? WHERE id=? AND status='queued'",
                (utcnow(), job_id),
            )
            if cur.rowcount > 0:
                log_event("job_cancel_requested", job_id=job_id)
                return {"ok": True, "status": "cancelled"}
    with db() as conn:
        conn.execute("UPDATE jobs SET status='cancelling' WHERE id=?", (job_id,))
    log_event("job_cancel_requested", job_id=job_id)
    return {"ok": True, "status": "cancelling"}


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, request: Request, user: dict = Depends(get_current_user)):
    check_csrf(request)
    job = _job_row(job_id, user)
    if job["status"] not in ("failed", "cancelled"):
        raise ApiError(409, "not_retryable", "Only failed or cancelled jobs can be retried.")
    with db() as conn:
        active = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE user_id=? AND status IN (?,?,?,?)",
            (user["id"], *ACTIVE_STATUSES[:4]),
        ).fetchone()["n"]
        if active >= settings.max_active_jobs_per_user:
            raise ApiError(429, "active_job_limit", "Too many active jobs.")
        # Remove a stale output from the previous attempt before requeueing:
        # both the row and the stored file.
        out_path = None
        if job.get("output_image_id"):
            row = conn.execute(
                "SELECT rel_path FROM images WHERE id=? AND kind='protected'", (job["output_image_id"],)
            ).fetchone()
            out_path = row["rel_path"] if row else None
            conn.execute("DELETE FROM images WHERE id=? AND kind='protected'", (job["output_image_id"],))
        conn.execute(
            """UPDATE jobs SET status='queued', stage='queued', progress=0, error_code=NULL,
               error_message=NULL, output_image_id=NULL, metrics_json=NULL, attempts=attempts+1,
               claimed_at=NULL, heartbeat_at=NULL, started_at=NULL, finished_at=NULL WHERE id=?""",
            (job_id,),
        )
    if out_path:
        from .storage import delete_file

        delete_file(out_path)
    log_event("job_retried", job_id=job_id)
    return {"ok": True, "status": "queued"}


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str, request: Request, user: dict = Depends(get_current_user)):
    check_csrf(request)
    job = _job_row(job_id, user)
    with db() as conn:
        # Remove the protected output row and file (the row is not cascaded by jobs).
        rel_path = None
        if job.get("output_image_id"):
            row = conn.execute(
                "SELECT rel_path FROM images WHERE id=? AND kind='protected'", (job["output_image_id"],)
            ).fetchone()
            rel_path = row["rel_path"] if row else None
            conn.execute("DELETE FROM images WHERE id=? AND kind='protected'", (job["output_image_id"],))
        conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
    if rel_path:
        from .storage import delete_file

        delete_file(rel_path)
    log_event("job_deleted", job_id=job_id)
    return {"ok": True}


@router.get("/jobs/{job_id}/report")
def job_report(job_id: str, user: dict = Depends(get_current_user)):
    job = _job_row(job_id, user)
    if job["status"] != "completed":
        raise ApiError(409, "not_completed", "Report is available for completed jobs.")
    metrics = json.loads(job["metrics_json"]) if job["metrics_json"] else {}
    config = json.loads(job["config_json"]) if job["config_json"] else {}
    original = _image_summary(job["image_id"])
    output = _image_summary(job["output_image_id"])
    return {
        "report_version": "1.0",
        "generated_at": utcnow(),
        "job": {
            "id": job["id"],
            "profile": job["profile"],
            "method": job["method"],
            "seed": job["seed"],
            "algorithm_version": job["algorithm_version"],
            "model_id": job["model_id"],
            "configuration": config,
            "created_at": job["created_at"],
            "started_at": job["started_at"],
            "finished_at": job["finished_at"],
        },
        "original": original,
        "output": output,
        "quality_metrics": metrics,
        "protection_effectiveness": {
            "measured_in_this_report": "none",
            "note": "The metrics above measure visual fidelity between the original and the "
            "protected image. They are NOT a measure of protection effectiveness. "
            "Protection effectiveness was not measured for this individual image; see the "
            "evaluation documentation for subsystem-level test results and their limits.",
        },
        "limitations": REPORT_LIMITATIONS,
    }


REPORT_LIMITATIONS = [
    "Protection raises the difficulty of some AI-editing pipelines under tested conditions; "
    "it does not make an image impossible to edit.",
    "Perturbations can be weakened or removed by common transformations: resizing, recompression "
    "(JPEG/WebP), screenshots, cropping, blur/denoising, and noise-then-upscale purification "
    "(Hoenig et al., arXiv:2406.12027).",
    "Effectiveness depends on the attacker's model and pipeline; it is not guaranteed against "
    "models the attack was not optimized against, and future model versions may bypass it.",
    "A determined attacker aware of the defense can use adaptive preprocessing or fine-tuning "
    "that substantially reduces its effect.",
    "This report does not certify the image against manipulation and must not be represented "
    "as such.",
]


@router.get("/stats")
def stats(user: dict = Depends(get_current_user)):
    with db() as conn:
        images = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(size_bytes),0) AS b FROM images WHERE user_id=? AND kind='original'",
            (user["id"],),
        ).fetchone()
        by_status = {
            r["status"]: r["n"]
            for r in conn.execute(
                "SELECT status, COUNT(*) AS n FROM jobs WHERE user_id=? GROUP BY status", (user["id"],)
            ).fetchall()
        }
        month_start = datetime.now(UTC).strftime("%Y-%m-01T00:00:00")
        monthly = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE user_id=? AND created_at >= ?",
            (user["id"], month_start),
        ).fetchone()["n"]
    return {
        "images": images["n"],
        "storage_bytes": images["b"],
        "storage_quota_bytes": settings.free_storage_mb * 1024 * 1024,
        "jobs_total": sum(by_status.values()),
        "jobs_by_status": by_status,
        "jobs_this_month": monthly,
        "monthly_quota": settings.free_monthly_jobs,
        "plan": user["plan"],
    }


@router.get("/config")
def config(user: dict = Depends(get_current_user)):
    with db() as conn:
        w = conn.execute("SELECT * FROM worker_status WHERE id=1").fetchone()
    diffusion_available = bool(w and w["diffusion_available"] and w["heartbeat_at"]
                               and _heartbeat_fresh(w["heartbeat_at"]))
    return {
        "profiles": public_profiles(),
        "methods": {
            "encoder_attack": {"available": True, "description": "PhotoGuard-method encoder attack"},
            "diffusion_attack": {
                "available": diffusion_available,
                "description": DIFFUSION_PROFILE.description,
            },
        },
        "limits": {
            "max_upload_mb": settings.max_upload_mb,
            "max_pixels": settings.max_pixels,
            "max_batch_files": settings.max_batch_files,
            "monthly_jobs": settings.free_monthly_jobs,
            "formats": ["JPEG", "PNG", "WebP"],
        },
        "retention_days": settings.retention_days,
    }


def _heartbeat_fresh(heartbeat_at: str) -> bool:
    try:
        age = (datetime.now(UTC) - datetime.fromisoformat(heartbeat_at)).total_seconds()
        return age < 120
    except ValueError:
        return False
