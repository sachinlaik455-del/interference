"""Authentication, authorization, and cross-user isolation."""
from tests.conftest import CSRF, make_png, register_and_login, upload_image


def test_register_login_me_logout(deployment):
    c = deployment
    register_and_login(c, "a@example.com")
    r = c.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == "a@example.com"
    r = c.post("/api/auth/logout", headers=CSRF)
    assert r.status_code == 200
    assert c.get("/api/auth/me").status_code == 401


def test_duplicate_email_rejected(deployment):
    c = deployment
    register_and_login(c, "dup@example.com")
    c.post("/api/auth/logout", headers=CSRF)
    r = c.post(
        "/api/auth/register", json={"email": "dup@example.com", "password": "longpassword1"}, headers=CSRF
    )
    assert r.status_code == 409


def test_wrong_password_rejected(deployment):
    c = deployment
    register_and_login(c, "b@example.com")
    c.post("/api/auth/logout", headers=CSRF)
    r = c.post("/api/auth/login", json={"email": "b@example.com", "password": "wrongpassword!"}, headers=CSRF)
    assert r.status_code == 401


def test_weak_password_rejected(deployment):
    r = deployment.post(
        "/api/auth/register", json={"email": "c@example.com", "password": "short"}, headers=CSRF
    )
    assert r.status_code == 422


def test_unauthenticated_access_denied(deployment):
    assert deployment.get("/api/images").status_code == 401
    assert deployment.get("/api/jobs").status_code == 401
    assert deployment.post("/api/jobs", json={"image_id": "x", "profile": "balanced"}, headers=CSRF).status_code == 401


def test_csrf_header_required(deployment):
    c = deployment
    register_and_login(c, "d@example.com")
    # No X-Requested-With on a mutation -> 403
    r = c.post("/api/auth/logout")
    assert r.status_code == 403


def test_cross_user_isolation(deployment):
    c = deployment
    user_a = register_and_login(c, "a@x.com")
    image = upload_image(c, make_png(), "secret.png")
    c.post("/api/auth/logout", headers=CSRF)

    register_and_login(c, "attacker@x.com")
    # Direct object reference: attacker cannot read or delete user A's image.
    assert c.get(f"/api/images/{image['id']}/content").status_code == 404
    assert c.delete(f"/api/images/{image['id']}", headers=CSRF).status_code == 404
    assert c.post("/api/jobs", json={"image_id": image["id"], "profile": "balanced"}, headers=CSRF).status_code == 404
    assert c.get("/api/auth/me").json()["id"] != user_a["id"]


def test_session_cookie_flags(deployment):
    r = deployment.post(
        "/api/auth/register", json={"email": "flag@x.com", "password": "longpassword1"}, headers=CSRF
    )
    set_cookie = r.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie or "samesite=lax" in set_cookie.lower()
