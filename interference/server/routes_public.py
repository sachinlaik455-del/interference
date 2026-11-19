"""Public, unauthenticated endpoints: landing-page configuration and the contact form."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ..engine.profiles import public_profiles
from .auth import check_csrf
from .config import settings
from .db import db, utcnow
from .ratelimit import client_ip, enforce

router = APIRouter(prefix="/api", tags=["public"])


@router.get("/public-config")
def public_config():
    """Landing-page facts: profiles, limits, retention. No session required."""
    return {
        "product": "Image Card",
        "profiles": public_profiles(),
        "limits": {
            "max_upload_mb": settings.max_upload_mb,
            "max_pixels": settings.max_pixels,
            "max_batch_files": settings.max_batch_files,
            "guest_max_files": settings.guest_max_files,
            "formats": ["JPEG", "PNG", "WebP"],
        },
        "guest": {
            "retention_hours": settings.guest_retention_hours,
            "uploads_per_day": settings.guest_uploads_per_day,
        },
        "account_retention_days": settings.retention_days,
    }


class ContactMessage(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    message: str = Field(min_length=10, max_length=5000)


@router.post("/contact", status_code=201)
def contact(body: ContactMessage, request: Request):
    check_csrf(request)
    enforce(request, "contact", (5, 3600), by_user=client_ip(request))
    email = body.email.strip()
    if "@" not in email or len(email) < 5:
        from .errors import ApiError

        raise ApiError(422, "invalid_email", "Enter a valid email address.")
    with db() as conn:
        conn.execute(
            "INSERT INTO contact_messages (id, email, message, created_at) VALUES (?,?,?,?)",
            (uuid.uuid4().hex, email, body.message.strip(), utcnow()),
        )
    return {"ok": True, "received_at": datetime.now(UTC).isoformat(timespec="seconds")}
