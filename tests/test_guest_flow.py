"""No-account (guest) protection flow, guest quotas, retention, public endpoints."""
from tests.conftest import CSRF, make_png, register_and_login, upload_image
from tests.test_uploads import _run_fake_job


def create_guest(c):
    r = c.post("/api/auth/guest", headers=CSRF)
    assert r.status_code == 201, r.text
    return r.json()


def test_guest_session_and_me(deployment):
    c = deployment
    guest = create_guest(c)
    me = c.get("/api/auth/me").json()
    assert me["is_guest"] is True
    assert me["plan"] == "guest"
    assert me["id"] == guest["id"]


def test_guest_full_journey(deployment, monkeypatch):
    c = deployment
    create_guest(c)
    img = upload_image(c, make_png(), "holiday.png")
    job_id = _run_fake_job(c, monkeypatch, img["id"])
    body = c.get(f"/api/jobs/{job_id}").json()
    assert body["status"] == "completed"
    out = c.get(f"/api/images/{body['output']['id']}/content")
    assert out.status_code == 200
    # Guest can delete everything themselves.
    assert c.delete(f"/api/images/{img['id']}", headers=CSRF).status_code == 200


def test_guest_batch_limit_is_tighter(deployment):
    c = deployment
    create_guest(c)
    files = [("files", (f"f{i}.png", make_png(32, 32), "image/png")) for i in range(3)]
    r = c.post("/api/images", files=files, headers=CSRF)
    assert r.status_code == 422
    assert "between 1 and 2" in r.json()["error"]["message"]


def test_guest_daily_upload_limit(deployment, monkeypatch):
    c = deployment
    create_guest(c)
    from interference.server import config

    monkeypatch.setattr(config.settings, "guest_uploads_per_day", 1)
    upload_image(c, make_png(), "one.png")
    r = c.post(
        "/api/images",
        files=[("files", ("two.png", make_png(32, 32), "image/png"))],
        headers=CSRF,
    )
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "guest_daily_limit"


def test_guest_active_job_cap(deployment, monkeypatch):
    c = deployment
    create_guest(c)
    from interference.server import config

    monkeypatch.setattr(config.settings, "guest_active_jobs", 1)
    a = upload_image(c, make_png(), "a.png")
    b = upload_image(c, make_png(), "b.png")
    assert c.post("/api/jobs", json={"image_id": a["id"], "profile": "balanced"}, headers=CSRF).status_code == 201
    r = c.post("/api/jobs", json={"image_id": b["id"], "profile": "balanced"}, headers=CSRF)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "active_job_limit"


def test_guest_artifacts_purge_after_24h(deployment):
    c = deployment
    create_guest(c)
    img = upload_image(c, make_png(), "temp.png")
    from interference.server.db import db
    from interference.server.storage import resolve_path
    from interference.worker.main import _purge_expired_files

    with db() as conn:
        rel = conn.execute("SELECT rel_path FROM images WHERE id=?", (img["id"],)).fetchone()["rel_path"]
    stored = resolve_path(rel)
    assert stored.exists()
    _purge_expired_files()  # guest cutoff (24h) has not passed yet
    assert stored.exists()

    # Age the image AND the guest identity beyond the guest window, then purge.
    with db() as conn:
        conn.execute(
            "UPDATE images SET created_at='2000-01-01T00:00:00' WHERE id=?", (img["id"],)
        )
        me = conn.execute("SELECT id FROM users WHERE is_guest=1").fetchone()
        conn.execute("UPDATE users SET created_at='2000-01-01T00:00:00' WHERE id=?", (me["id"],))
    _purge_expired_files()
    assert not stored.exists()
    with db() as conn:
        assert conn.execute("SELECT 1 FROM images WHERE id=?", (img["id"],)).fetchone() is None
        assert conn.execute("SELECT 1 FROM users WHERE id=?", (me["id"],)).fetchone() is None


def test_register_claims_guest_workspace(deployment, monkeypatch):
    c = deployment
    create_guest(c)
    img = upload_image(c, make_png(), "mine.png")
    _run_fake_job(c, monkeypatch, img["id"])
    # Registering from the same browser keeps the guest's images and jobs.
    r = c.post(
        "/api/auth/register",
        json={"email": "upgraded@example.com", "password": "longpassword1"},
        headers=CSRF,
    )
    assert r.status_code == 201
    me = c.get("/api/auth/me").json()
    assert me["is_guest"] is False
    listing = c.get("/api/images").json()
    assert listing["total"] == 1
    assert listing["images"][0]["id"] == img["id"]


def test_public_config_requires_no_auth(deployment):
    r = deployment.get("/api/public-config")
    assert r.status_code == 200
    body = r.json()
    assert body["product"] == "Image Card"
    assert body["guest"]["retention_hours"] == 24
    assert {p["name"] for p in body["profiles"]} >= {"balanced", "strong", "research"}


def test_contact_form_stores_message(deployment):
    from interference.server.db import db

    r = deployment.post(
        "/api/contact",
        json={"email": "person@example.com", "message": "The site works well, thank you."},
        headers=CSRF,
    )
    assert r.status_code == 201
    with db() as conn:
        row = conn.execute(
            "SELECT email, message FROM contact_messages ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row["email"] == "person@example.com"
    assert "thank you" in row["message"]


def test_contact_validates_and_rate_limits(deployment):
    r = deployment.post(
        "/api/contact", json={"email": "nope", "message": "x" * 20}, headers=CSRF
    )
    assert r.status_code == 422
    from interference.server import config

    limit = config.settings.rate_guest_create
    # 5/hour on contact; fire until blocked.
    codes = []
    for _ in range(limit[0] + 1):
        r = deployment.post(
            "/api/contact",
            json={"email": "p@example.com", "message": "x" * 20},
            headers=CSRF,
        )
        codes.append(r.status_code)
    assert codes[-1] == 429


def test_account_quotas_unchanged_for_registered_users(deployment, monkeypatch):
    c = deployment
    register_and_login(c, "acc@example.com")
    from interference.server import config

    monkeypatch.setattr(config.settings, "max_batch_files", 3)
    files = [("files", (f"f{i}.png", make_png(32, 32), "image/png")) for i in range(3)]
    r = c.post("/api/images", files=files, headers=CSRF)
    assert r.status_code == 201  # accounts keep the larger batch cap guests don't get
