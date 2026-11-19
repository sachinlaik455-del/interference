"""Job execution pipeline: validate -> process -> evaluate -> complete.

Runs inside the worker process; owns GPU model lifecycle and writes real progress.
"""
import json

from ..engine import ALGORITHM_VERSION, InvalidImage, inspect_image, load_validated
from ..engine import diffusion_attack
from ..engine.encoder_attack import EngineError, ProtectionCancelled, protect_image
from ..engine.metrics import compute_quality_metrics
from ..engine.models import registry
from ..engine.profiles import DIFFUSION_PROFILE, get_profile
from ..server.config import settings
from ..server.db import db, utcnow
from ..server.errors import log_event
from ..server.storage import read_file, save_file


class _Canceller:
    def __init__(self, job_id: str) -> None:
        self.job_id = job_id
        self._last = False

    def check(self) -> bool:
        with db() as conn:
            row = conn.execute("SELECT status FROM jobs WHERE id=?", (self.job_id,)).fetchone()
        self._last = bool(row and row["status"] in ("cancelling", "cancelled"))
        return self._last

    @property
    def cancelled(self) -> bool:
        return self._last


def _set(job_id: str, **fields) -> None:
    keys = ", ".join(f"{k}=?" for k in fields)
    with db() as conn:
        conn.execute(f"UPDATE jobs SET {keys} WHERE id=?", (*fields.values(), job_id))


def run_job(job_id: str) -> None:
    with db() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if job is None:
        return
    job = dict(job)
    if job["status"] != "queued":
        return  # cancelled/claimed race

    canceller = _Canceller(job_id)
    started = utcnow()
    # Guarded claim: only transition queued -> validating. A concurrent worker or a
    # cancel landing between our read and write must not be overwritten.
    with db() as conn:
        cur = conn.execute(
            """UPDATE jobs SET status='validating', stage='validating', progress=0.0,
               started_at=?, claimed_at=?, heartbeat_at=? WHERE id=? AND status='queued'""",
            (started, started, started, job_id),
        )
        if cur.rowcount == 0:
            return

    try:
        # Stage 1: validate the stored original again (defends against storage drift).
        with db() as conn:
            img = conn.execute("SELECT * FROM images WHERE id=?", (job["image_id"],)).fetchone()
        if img is None:
            raise EngineError("Original image record missing.")
        original_bytes = read_file(img["rel_path"])
        try:
            inspect_image(original_bytes, settings.max_pixels)
        except InvalidImage as exc:
            raise EngineError(f"Stored original failed validation: {exc.message}")
        pil_image, meta = load_validated(original_bytes, settings.max_pixels)
        _set(job_id, stage="queued", progress=0.0, heartbeat_at=utcnow())

        # Stage 2: protection.
        profile = get_profile(job["profile"]) if job["profile"] in ("balanced", "strong", "research") else DIFFUSION_PROFILE
        _set(job_id, status="processing", stage="processing", heartbeat_at=utcnow())

        def progress(fraction: float) -> None:
            _set(job_id, progress=round(fraction, 4), heartbeat_at=utcnow())

        seed = int(job["seed"] or 0)
        if profile.method == "encoder_attack":
            output_image, stats = protect_image(
                pil_image, registry.vae(), profile, seed,
                device=registry.device, cancel_check=canceller.check, progress_cb=progress,
            )
        else:
            pipe = registry.pipeline()
            output_image, stats = diffusion_attack.protect_image(
                pil_image, pipe, profile, seed,
                device=registry.device, cancel_check=canceller.check, progress_cb=progress,
            )
        if canceller.cancelled:
            raise ProtectionCancelled()

        # Stage 3: persist output.
        _set(job_id, status="evaluating", stage="evaluating", progress=1.0, heartbeat_at=utcnow())
        import io

        buf = io.BytesIO()
        output_image.save(buf, format="PNG")
        out_bytes = buf.getvalue()
        rel_path, out_sha = save_file(job["user_id"], out_bytes)

        import numpy as np
        from PIL import Image as PILImage

        orig_arr = np.asarray(pil_image, dtype=np.uint8)
        out_arr = np.asarray(output_image, dtype=np.uint8)
        metrics = compute_quality_metrics(
            orig_arr, out_arr, registry.lpips_fn() if registry.cuda_ok() else None, device=registry.device
        )
        metrics["attack_stats"] = stats
        metrics["output_format"] = "PNG"
        metrics["original_sha256"] = img["sha256"]
        metrics["output_sha256"] = out_sha
        metrics["output_size_bytes"] = len(out_bytes)

        config_json = json.dumps({
            "method": profile.method,
            "eps_linf_pm1": profile.eps,
            "iters": profile.iters,
            "step_size": profile.step_size,
            "attack_resolution": profile.attack_res,
            "seed": seed,
            "attack_stats": stats,
        })
        with db() as conn:
            out_id = _insert_output_image(conn, job, img["display_name"], out_bytes, rel_path, out_sha, output_image)
            conn.execute(
                """UPDATE jobs SET status='completed', stage='completed', progress=1.0,
                   output_image_id=?, metrics_json=?, config_json=?, algorithm_version=?,
                   finished_at=?, heartbeat_at=? WHERE id=?""",
                (out_id, json.dumps(metrics), config_json, ALGORITHM_VERSION, utcnow(), utcnow(), job_id),
            )
        log_event("job_completed", job_id=job_id, seconds=stats.get("elapsed_seconds"))

    except ProtectionCancelled:
        _set(job_id, status="cancelled", stage="cancelled", error_code="cancelled",
             error_message="Cancelled by user.", finished_at=utcnow())
        log_event("job_cancelled", job_id=job_id)
    except EngineError as exc:
        _set(job_id, status="failed", stage="failed", error_code="engine_error",
             error_message=str(exc), finished_at=utcnow())
        log_event("job_failed", job_id=job_id, code="engine_error")
    except Exception as exc:  # noqa: BLE001 — worker must never crash silently
        _set(job_id, status="failed", stage="failed", error_code="processing_error",
             error_message=_safe_message(exc), finished_at=utcnow())
        log_event("job_failed", job_id=job_id, code="processing_error", type=type(exc).__name__)
    finally:
        if job.get("profile") in ("diffusion",):
            registry.unload_pipeline()


def _safe_message(exc: Exception) -> str:
    text = f"{type(exc).__name__}"
    msg = str(exc)[:200]
    if msg and "storage" not in msg.lower() and "/" not in msg and "\\" not in msg:
        text += f": {msg}"
    return text


def _insert_output_image(conn, job, display_name: str, out_bytes, rel_path, out_sha, output_image) -> str:
    import uuid

    out_id = uuid.uuid4().hex
    conn.execute(
        """INSERT INTO images (id, user_id, kind, display_name, rel_path, sha256,
           size_bytes, width, height, format, had_alpha, has_icc, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            out_id, job["user_id"], "protected",
            display_name + " (protected)",
            rel_path, out_sha, len(out_bytes), output_image.width, output_image.height,
            "PNG", 0, 0, utcnow(),
        ),
    )
    return out_id
