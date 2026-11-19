"""Regression tests for security-audit findings (M3, M4, L1, M5)."""
from tests.conftest import CSRF, make_png, register_and_login, upload_image
from tests.test_uploads import _run_fake_job


def test_retry_does_not_orphan_output_file(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    job_id = _run_fake_job(c, monkeypatch, img["id"])
    body = c.get(f"/api/jobs/{job_id}").json()
    out_id = body["output"]["id"]
    out = c.get(f"/api/images/{out_id}/content")
    from interference.server.db import db
    from interference.server.storage import resolve_path

    rel_path = None
    with db() as conn:
        row = conn.execute("SELECT rel_path FROM images WHERE id=?", (out_id,)).fetchone()
        rel_path = row["rel_path"]
    stored_file = resolve_path(rel_path)
    assert stored_file.exists()

    # Force failure, then retry: output row AND file must be cleaned up.
    from interference.server.db import db as _db

    with _db() as conn:
        conn.execute("UPDATE jobs SET status='failed', error_code='engine_error' WHERE id=?", (job_id,))
    assert c.post(f"/api/jobs/{job_id}/retry", headers=CSRF).status_code == 200
    with db() as conn:
        assert conn.execute("SELECT 1 FROM images WHERE id=?", (out_id,)).fetchone() is None
    assert not stored_file.exists()


def test_delete_image_removes_output_rows_and_files(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    job_id = _run_fake_job(c, monkeypatch, img["id"])
    body = c.get(f"/api/jobs/{job_id}").json()
    out_id = body["output"]["id"]

    from interference.server.db import db
    from interference.server.storage import resolve_path

    with db() as conn:
        out_rel = conn.execute("SELECT rel_path FROM images WHERE id=?", (out_id,)).fetchone()["rel_path"]
    out_file = resolve_path(out_rel)
    assert out_file.exists()

    assert c.delete(f"/api/images/{img['id']}", headers=CSRF).status_code == 200
    with db() as conn:
        assert conn.execute("SELECT 1 FROM images WHERE id=?", (out_id,)).fetchone() is None
        assert conn.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone() is None
    assert not out_file.exists()
    # No ghost rows in listings.
    listing = c.get("/api/images").json()
    assert listing["total"] == 0


def test_resolve_path_rejects_escape_via_parent_dirs():
    from interference.server import config
    from interference.server.storage import resolve_path

    try:
        resolve_path("../evil/payload.txt")
    except ValueError:
        return
    # Only acceptable if the resolved path genuinely stayed inside the root,
    # which it cannot for a ../-prefixed key.
    raise AssertionError("resolve_path accepted a path outside the storage root")


def test_worker_claim_guard_prevents_cancel_overwrite(deployment, monkeypatch):
    """A job cancelled while queued must not be overwritten by the worker's claim."""
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "balanced"}, headers=CSRF)
    job_id = r.json()["id"]
    # User cancels while queued.
    assert c.post(f"/api/jobs/{job_id}/cancel", headers=CSRF).json()["status"] == "cancelled"
    # Worker's guarded claim must refuse to revive it.
    from interference.worker.pipeline import run_job

    run_job(job_id)
    body = c.get(f"/api/jobs/{job_id}").json()
    assert body["status"] == "cancelled"
