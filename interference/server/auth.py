"""Password hashing (scrypt), session tokens, and auth/CSRF dependencies."""
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request, Response

from .config import settings
from .db import db, utcnow

SESSION_COOKIE = "interference_session"

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.scrypt(
            password.encode(),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(bytes.fromhex(dk_hex)),
        )
        return hmac.compare_digest(dk, bytes.fromhex(dk_hex))
    except (ValueError, TypeError):
        return False


def create_session(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(hours=settings.session_ttl_hours)
    # Cookie value is signed so a tampered token never reaches a DB lookup.
    signed = f"{token}.{_sign(token)}"
    with db() as conn:
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
            (hashlib.sha256(token.encode()).hexdigest(), user_id, utcnow(), expires.isoformat(timespec="seconds")),
        )
    return signed


def _sign(token: str) -> str:
    return hmac.new(settings.secret_key.encode(), token.encode(), hashlib.sha256).hexdigest()[:32]


def destroy_session(signed_token: str) -> None:
    token = _unsigned_token(signed_token)
    if token:
        with db() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))


def _unsigned_token(signed_token: str) -> str | None:
    token, _, sig = signed_token.partition(".")
    if not token or not sig or not hmac.compare_digest(_sign(token), sig):
        return None
    return token


def set_session_cookie(response: Response, signed_token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        signed_token,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def _session_user(request: Request):
    signed = request.cookies.get(SESSION_COOKIE)
    if not signed:
        return None
    token = _unsigned_token(signed)
    if not token:
        return None
    with db() as conn:
        row = conn.execute(
            """SELECT u.id, u.email, u.plan, u.is_guest, u.created_at, s.expires_at FROM sessions s
               JOIN users u ON u.id = s.user_id WHERE s.token_hash=?""",
            (hashlib.sha256(token.encode()).hexdigest(),),
        ).fetchone()
    if row is None:
        return None
    if row["expires_at"] < utcnow():
        destroy_session(signed)
        return None
    return {
        "id": row["id"],
        "email": row["email"],
        "plan": row["plan"],
        "is_guest": bool(row["is_guest"]),
        "created_at": row["created_at"],
    }


def get_current_user(request: Request) -> dict:
    user = _session_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "Sign in required."})
    return user


def require_same_user(user: dict, resource_user_id: str) -> None:
    if user["id"] != resource_user_id:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Resource not found."})


def check_csrf(request: Request) -> None:
    """SPA-only API: SameSite=Lax cookie plus a required custom header on mutations."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if request.headers.get("X-Requested-With") != "XMLHttpRequest":
            raise HTTPException(status_code=403, detail={"code": "csrf", "message": "Missing header."})
