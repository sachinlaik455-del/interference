"""Image upload, retrieval, and deletion. All ownership checks are server-side."""
import io
import uuid

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse

from ..engine import InvalidImage, inspect_image
from .auth import check_csrf, get_current_user, require_same_user
from .config import settings
from .db import db, utcnow
from .errors import ApiError, log_event
from .ratelimit import enforce
from .storage import delete_file, resolve_path, save_file

router = APIRouter(prefix="/api/images", tags=["images"])

_CONTENT_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
_SAFE_EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


def _get_image_for_user(image_id: str, user: dict) -> dict:
    with db() as conn:
        row = conn.execute("SELECT * FROM images WHERE id=?", (image_id,)).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Image not found.")
    require_same_user(user, row["user_id"])
    return dict(row)


def _display_name(name: str) -> str:
    """Strip any path/extension trickery; keep a short, safe display name."""
    base = name.replace("\\", "/").split("/")[-1]
    base = "".join(ch for ch in base if ch.isalnum() or ch in " ._-()[]").strip()
    return (base[:120] or "image")


def _day_ago() -> str:
    from datetime import UTC, datetime, timedelta

    return (datetime.now(UTC) - timedelta(hours=24)).isoformat(timespec="seconds")


@router.post("", status_code=201)
def upload_images(
    request: Request,
    files: list[UploadFile] = File(...),
    user: dict = Depends(get_current_user),
):
    check_csrf(request)
    enforce(request, "upload", settings.rate_upload, by_user=user["id"])
    batch_cap = settings.guest_max_files if user["is_guest"] else settings.max_batch_files
    if not files or len(files) > batch_cap:
        raise ApiError(422, "batch_limit", f"Upload between 1 and {batch_cap} files.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    quota_bytes = (settings.guest_storage_mb if user["is_guest"] else settings.free_storage_mb) * 1024 * 1024
    created = []
    for f in files:
        data = f.file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ApiError(413, "file_too_large", f"Each file must be at most {settings.max_upload_mb} MB.")
        try:
            meta = inspect_image(data, settings.max_pixels)
        except InvalidImage as exc:
            raise ApiError(422, exc.code, exc.message) from None

        rel_path, digest = save_file(user["id"], data)
        display_name = _display_name(f.filename or "image")
        image_id = uuid.uuid4().hex
        # Store the EXIF-oriented dimensions so records match what the user sees
        # (browsers orient JPEGs automatically) and what the engine will produce.
        from PIL import Image as PILImage
        from PIL import ImageOps

        with PILImage.open(io.BytesIO(data)) as im:
            oriented = ImageOps.exif_transpose(im)
            ow, oh = oriented.size
        # Quota check and insert share one transaction so concurrent uploads
        # cannot both pass the check against a stale baseline (SQLite serializes writers).
        try:
            with db() as conn:
                if user["is_guest"]:
                    recent = conn.execute(
                        "SELECT COUNT(*) AS n FROM images WHERE user_id=? AND created_at >= ?",
                        (user["id"], _day_ago()),
                    ).fetchone()["n"]
                    if recent + len(files) > settings.guest_uploads_per_day:
                        raise ApiError(
                            429, "guest_daily_limit",
                            f"Guest limit: {settings.guest_uploads_per_day} images per day. "
                            "Create a free account for a larger allowance.",
                        )
                used = conn.execute(
                    "SELECT COALESCE(SUM(size_bytes),0) AS b FROM images WHERE user_id=?",
                    (user["id"],),
                ).fetchone()["b"]
                if used + len(data) > quota_bytes:
                    raise ApiError(413, "storage_quota", "Storage quota exceeded. Delete some images first.")
                conn.execute(
                    """INSERT INTO images (id, user_id, kind, display_name, rel_path, sha256,
                       size_bytes, width, height, format, had_alpha, has_icc, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        image_id, user["id"], "original", display_name, rel_path, digest,
                        len(data), ow, oh, meta.format,
                        int(meta.had_alpha), int(meta.has_icc), utcnow(),
                    ),
                )
        except ApiError:
            delete_file(rel_path)
            raise
        log_event("image_uploaded", image_id=image_id, format=meta.format, pixels=meta.width * meta.height)
        created.append({"id": image_id, "display_name": display_name, "width": meta.width,
                        "height": meta.height, "format": meta.format, "size_bytes": len(data)})
    return {"images": created}


@router.get("")
def list_images(
    user: dict = Depends(get_current_user),
    q: str = "",
    status: str = "",
    sort: str = "newest",
    limit: int = 20,
    offset: int = 0,
):
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    where = "i.user_id=? AND i.kind='original'"
    params: list = [user["id"]]
    if q:
        where += " AND i.display_name LIKE ?"
        params.append(f"%{q[:100]}%")
    if status:
        where += " AND j.status=?"
        params.append(status)
    order = "i.created_at DESC" if sort != "oldest" else "i.created_at ASC"
    with db() as conn:
        rows = conn.execute(
            f"""SELECT i.*, j.status AS job_status, j.id AS job_id,
                       COUNT(*) OVER () AS total
                FROM images i
                LEFT JOIN jobs j ON j.id = (
                    SELECT id FROM jobs WHERE image_id = i.id
                    ORDER BY created_at DESC LIMIT 1)
                WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?""",
            (*params, limit, offset),
        ).fetchall()
    total = rows[0]["total"] if rows else 0
    return {
        "total": total,
        "images": [
            {
                "id": r["id"],
                "display_name": r["display_name"],
                "width": r["width"],
                "height": r["height"],
                "format": r["format"],
                "size_bytes": r["size_bytes"],
                "created_at": r["created_at"],
                "job_id": r["job_id"],
                "job_status": r["job_status"],
            }
            for r in rows
        ],
    }


@router.get("/{image_id}/content")
def image_content(image_id: str, user: dict = Depends(get_current_user)):
    img = _get_image_for_user(image_id, user)
    path = resolve_path(img["rel_path"])
    if not path.exists():
        raise ApiError(404, "file_missing", "Stored file is missing.")
    return FileResponse(
        path,
        media_type=_CONTENT_TYPES.get(img["format"], "application/octet-stream"),
        filename=f"{img['display_name']}.{_SAFE_EXT.get(img['format'], 'bin')}",
    )


@router.get("/{image_id}")
def image_detail(image_id: str, user: dict = Depends(get_current_user)):
    img = _get_image_for_user(image_id, user)
    # Whitelist fields: no storage paths, hashes, or user ids in API responses.
    return {
        "id": img["id"],
        "kind": img["kind"],
        "display_name": img["display_name"],
        "width": img["width"],
        "height": img["height"],
        "format": img["format"],
        "size_bytes": img["size_bytes"],
        "created_at": img["created_at"],
        "protected": _protected_for(img["id"]),
    }


def _protected_for(original_id: str) -> dict | None:
    with db() as conn:
        row = conn.execute(
            """SELECT o.*, j.id AS job_id FROM jobs j
               JOIN images o ON o.id = j.output_image_id
               WHERE j.image_id=? AND j.status='completed'
               ORDER BY j.finished_at DESC LIMIT 1""",
            (original_id,),
        ).fetchone()
    if row is None:
        return None
    # Same field whitelist as image_detail: no storage paths, hashes, or user ids.
    d = dict(row)
    return {
        "id": d["id"],
        "display_name": d["display_name"],
        "width": d["width"],
        "height": d["height"],
        "format": d["format"],
        "size_bytes": d["size_bytes"],
        "created_at": d["created_at"],
        "job_id": d["job_id"],
    }


@router.delete("/{image_id}")
def delete_image(image_id: str, request: Request, user: dict = Depends(get_current_user)):
    check_csrf(request)
    img = _get_image_for_user(image_id, user)
    with db() as conn:
        rel_paths = [
            r["rel_path"]
            for r in conn.execute(
                """SELECT rel_path FROM images WHERE id=?
                   OR id IN (SELECT output_image_id FROM jobs WHERE image_id=?)""",
                (img["id"], img["id"]),
            ).fetchall()
        ]
        # Delete original AND protected output rows (jobs.output_image_id is
        # ON DELETE SET NULL, so the output row must be removed explicitly).
        conn.execute(
            "DELETE FROM images WHERE id=? OR id IN (SELECT output_image_id FROM jobs WHERE image_id=?)",
            (img["id"], img["id"]),
        )
        conn.execute("DELETE FROM jobs WHERE image_id=?", (img["id"],))
    for rel in rel_paths:
        delete_file(rel)
    log_event("image_deleted", image_id=img["id"])
    return {"ok": True}
