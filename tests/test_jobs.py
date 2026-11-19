"""Job lifecycle: create, process (stubbed engine), cancel, retry, duplicate, quota, report."""
from tests.conftest import CSRF, make_png, register_and_login, upload_image
from tests.test_uploads import _run_fake_job


def test_full_job_lifecycle(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    job_id = _run_fake_job(c, monkeypatch, img["id"])

    r = c.get(f"/api/jobs/{job_id}")
    body = r.json()
    assert body["status"] == "completed"
    assert body["output"]["id"]
    assert body["metrics"]["psnr"] > 30  # one pixel changed on a flat image

    # Output downloads and is a PNG with identical dimensions.
    out = c.get(f"/api/images/{body['output']['id']}/content")
    assert out.status_code == 200
    assert out.headers["content-type"].startswith("image/png")
    assert body["output"]["width"] == img["width"]

    # Original bytes unchanged (different file, different hash).
    orig = c.get(f"/api/images/{img['id']}/content")
    assert orig.content != out.content

    # Report is available and honest.
    rep = c.get(f"/api/jobs/{job_id}/report")
    assert rep.status_code == 200
    assert rep.json()["protection_effectiveness"]["measured_in_this_report"] == "none"
    assert rep.json()["quality_metrics"]["psnr"] == body["metrics"]["psnr"]


def test_duplicate_active_job_rejected(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "balanced"}, headers=CSRF)
    assert r.status_code == 201
    r2 = c.post("/api/jobs", json={"image_id": img["id"], "profile": "balanced"}, headers=CSRF)
    assert r2.status_code == 409


def test_unknown_profile_rejected(deployment):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "ultra-9000"}, headers=CSRF)
    assert r.status_code == 422


def test_cancel_queued_job(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "balanced"}, headers=CSRF)
    job_id = r.json()["id"]
    r = c.post(f"/api/jobs/{job_id}/cancel", headers=CSRF)
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"
    # Retry works after cancellation.
    assert c.post(f"/api/jobs/{job_id}/retry", headers=CSRF).status_code == 200


def test_failed_job_reports_error_and_retries(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "balanced"}, headers=CSRF)
    job_id = r.json()["id"]

    from interference.engine.encoder_attack import EngineError
    from interference.worker import pipeline

    def boom(*a, **k):
        raise EngineError("Attack optimization diverged (non-finite loss).")

    monkeypatch.setattr(pipeline, "protect_image", boom)
    monkeypatch.setattr(pipeline.registry, "vae", lambda: None, raising=False)
    monkeypatch.setattr(pipeline.registry, "device", "cpu", raising=False)
    pipeline.run_job(job_id)
    body = c.get(f"/api/jobs/{job_id}").json()
    assert body["status"] == "failed"
    assert body["error_code"] == "engine_error"

    # Retry the same job with a working engine stub: it must complete.
    def fake_protect(pil_image, vae, config, seed, device="cpu", cancel_check=None, progress_cb=None):
        out = pil_image.copy()
        out.putpixel((0, 0), (0, 0, 0))
        return out, {"attack_resolution": [32, 32], "iterations": 1, "final_loss": 0.1, "elapsed_seconds": 0.01}

    monkeypatch.setattr(pipeline, "protect_image", fake_protect)
    assert c.post(f"/api/jobs/{job_id}/retry", headers=CSRF).status_code == 200
    pipeline.run_job(job_id)
    body = c.get(f"/api/jobs/{job_id}").json()
    assert body["status"] == "completed"


def test_cancellation_during_processing(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "balanced"}, headers=CSRF)
    job_id = r.json()["id"]

    from interference.engine.encoder_attack import ProtectionCancelled
    from interference.worker import pipeline

    def slow_protect(pil_image, vae, config, seed, device="cpu", cancel_check=None, progress_cb=None):
        progress_cb(0.1)
        assert cancel_check is not None
        # Simulate the user cancelling mid-run; the engine must observe it.
        c.post(f"/api/jobs/{job_id}/cancel", headers=CSRF)
        if cancel_check():
            raise ProtectionCancelled()
        raise AssertionError("cancel_check should have returned True")

    monkeypatch.setattr(pipeline, "protect_image", slow_protect)
    monkeypatch.setattr(pipeline.registry, "vae", lambda: None, raising=False)
    monkeypatch.setattr(pipeline.registry, "device", "cpu", raising=False)
    pipeline.run_job(job_id)
    body = c.get(f"/api/jobs/{job_id}").json()
    assert body["status"] == "cancelled"


def test_monthly_quota_enforced(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    from interference.server import config

    monkeypatch.setattr(config.settings, "free_monthly_jobs", 1)
    img = upload_image(c, make_png())
    _run_fake_job(c, monkeypatch, img["id"])
    # Same image, second job this month -> quota hit (profile differs to avoid duplicate check).
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "strong"}, headers=CSRF)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "monthly_quota"


def test_history_filters_and_pagination(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    for i in range(3):
        img = upload_image(c, make_png(), f"p{i}.png")
        _run_fake_job(c, monkeypatch, img["id"])
    r = c.get("/api/jobs?limit=2").json()
    assert r["total"] == 3
    assert len(r["jobs"]) == 2
    r = c.get("/api/jobs?status=completed").json()
    assert r["total"] == 3
    r = c.get("/api/jobs?status=failed").json()
    assert r["total"] == 0
    r = c.get("/api/jobs?q=p1").json()
    assert r["total"] == 1


def test_stats_are_real(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    _run_fake_job(c, monkeypatch, img["id"])
    s = c.get("/api/stats").json()
    assert s["images"] == 1
    assert s["jobs_by_status"]["completed"] == 1
    assert s["storage_bytes"] > 0
    assert s["jobs_this_month"] == 1


def test_worker_stale_job_recovery(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.post("/api/jobs", json={"image_id": img["id"], "profile": "balanced"}, headers=CSRF)
    job_id = r.json()["id"]
    from interference.server.db import db
    from interference.worker.main import _recover_stale_jobs

    # Simulate a claimed job whose worker died: processing status, old heartbeat.
    with db() as conn:
        conn.execute(
            "UPDATE jobs SET status='processing', heartbeat_at='2000-01-01T00:00:00', attempts=0 WHERE id=?",
            (job_id,),
        )
    _recover_stale_jobs()
    body = c.get(f"/api/jobs/{job_id}").json()
    assert body["status"] == "queued"

    # After 3 failed attempts it becomes permanently failed.
    with db() as conn:
        conn.execute(
            "UPDATE jobs SET status='processing', heartbeat_at='2000-01-01T00:00:00', attempts=3 WHERE id=?",
            (job_id,),
        )
    _recover_stale_jobs()
    body = c.get(f"/api/jobs/{job_id}").json()
    assert body["status"] == "failed"
    assert body["error_code"] == "worker_lost"
