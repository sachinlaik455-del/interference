"""Authentication and account routes."""
import re
import uuid

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from .auth import (
    SESSION_COOKIE,
    check_csrf,
    clear_session_cookie,
    create_session,
    destroy_session,
    get_current_user,
    hash_password,
    set_session_cookie,
    verify_password,
)
from .config import settings
from .db import db, utcnow
from .errors import ApiError, log_event
from .ratelimit import enforce
from .storage import delete_user_files

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Credentials(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=200)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class AccountDelete(BaseModel):
    password: str


def _validate_email(email: str) -> str:
    email = email.strip().lower()
    if not _EMAIL_RE.match(email) or len(email) > 254:
        raise ApiError(422, "invalid_email", "Enter a valid email address.")
    return email


def _validate_password(password: str) -> str:
    if len(password) < 10:
        raise ApiError(422, "weak_password", "Password must be at least 10 characters.")
    if len(password) > 200:
        raise ApiError(422, "weak_password", "Password must be at most 200 characters.")
    return password


@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, response: Response):
    enforce(request, "register", (5, 3600))
    email = _validate_email(body.email)
    password = _validate_password(body.password)
    with db() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise ApiError(409, "email_taken", "An account with this email already exists.")
        user_id = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO users (id, email, password_hash, plan, is_guest, created_at) VALUES (?,?,?,?,?,?)",
            (user_id, email, hash_password(password), "free", 0, utcnow()),
        )
        # A visitor who registered from a guest workspace keeps their images and jobs.
        guest = _current_guest_row(request)
        if guest is not None:
            guest_id = guest["id"]
            conn.execute("UPDATE images SET user_id=? WHERE user_id=?", (user_id, guest_id))
            conn.execute("UPDATE jobs SET user_id=? WHERE user_id=?", (user_id, guest_id))
            conn.execute("DELETE FROM users WHERE id=?", (guest_id,))
    signed = create_session(user_id)
    set_session_cookie(response, signed)
    log_event("user_registered", user_id=user_id)
    return {"id": user_id, "email": email, "plan": "free", "is_guest": False}


def _current_guest_row(request: Request):
    """Resolve the signed session cookie to a guest user row, if any."""
    import hashlib

    from .auth import _unsigned_token

    signed = request.cookies.get(SESSION_COOKIE)
    if not signed:
        return None
    token = _unsigned_token(signed)
    if not token:
        return None
    with db() as conn:
        return conn.execute(
            """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token_hash=? AND u.is_guest=1""",
            (hashlib.sha256(token.encode()).hexdigest(),),
        ).fetchone()


@router.post("/guest", status_code=201)
def create_guest(request: Request, response: Response):
    """Anonymous protection: an identity cookie without any account."""
    enforce(request, "guest_create", settings.rate_guest_create)
    with db() as conn:
        user_id = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO users (id, email, password_hash, plan, is_guest, created_at) VALUES (?,?,?,?,?,?)",
            (user_id, f"guest-{user_id[:12]}@local.invalid", "-", "guest", 1, utcnow()),
        )
    signed = create_session(user_id)
    set_session_cookie(response, signed)
    log_event("guest_created", user_id=user_id)
    return {"id": user_id, "plan": "guest", "is_guest": True}


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    enforce(request, "login", (10, 300))
    email = body.email.strip().lower()
    with db() as conn:
        row = conn.execute("SELECT id, password_hash, plan FROM users WHERE email=?", (email,)).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise ApiError(401, "invalid_credentials", "Incorrect email or password.")
    signed = create_session(row["id"])
    set_session_cookie(response, signed)
    log_event("user_login", user_id=row["id"])
    return {"id": row["id"], "email": email, "plan": row["plan"]}


@router.post("/logout")
def logout(request: Request, response: Response):
    check_csrf(request)
    signed = request.cookies.get(SESSION_COOKIE)
    if signed:
        destroy_session(signed)
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user


@router.put("/password")
def change_password(body: PasswordChange, request: Request, user: dict = Depends(get_current_user)):
    check_csrf(request)
    enforce(request, "password_change", (5, 3600), by_user=user["id"])
    with db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
    if row is None or not verify_password(body.current_password, row["password_hash"]):
        raise ApiError(401, "invalid_credentials", "Current password is incorrect.")
    new_password = _validate_password(body.new_password)
    with db() as conn:
        conn.execute(
            "UPDATE users SET password_hash=? WHERE id=?",
            (hash_password(new_password), user["id"]),
        )
        # Invalidate every existing session after a password change.
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
    log_event("password_changed", user_id=user["id"])
    return {"ok": True}


@router.delete("/account")
def delete_account(body: AccountDelete, request: Request, response: Response, user: dict = Depends(get_current_user)):
    check_csrf(request)
    enforce(request, "account_delete", (3, 3600), by_user=user["id"])
    with db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise ApiError(401, "invalid_credentials", "Password is incorrect.")
    user_id = user["id"]
    # DB cascades remove sessions, images, jobs; storage cleanup removes the bytes.
    with db() as conn:
        conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    delete_user_files(user_id)
    clear_session_cookie(response)
    log_event("account_deleted", user_id=user_id)
    return {"ok": True}
