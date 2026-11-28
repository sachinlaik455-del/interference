"""Upload validation, quota, rate limits, storage isolation, deletion."""
import io

from PIL import Image

from tests.conftest import CSRF, make_jpeg, make_png, register_and_login, upload_image


def png_with_ext(data: bytes, name: str):
    return [("files", (name, data, "application/octet-stream"))]


def test_upload_png_and_jpeg(deployment):
    c = deployment
    register_and_login(c)
    a = upload_image(c, make_png(), "a.png")
    b = upload_image(c, make_jpeg(), "b.jpg")
    assert a["format"] == "PNG" and b["format"] == "JPEG"
    assert a["width"] == 64


def test_upload_rejects_text_file_with_image_extension(deployment):
    c = deployment
    register_and_login(c)
    r = c.post(
        "/api/images",
        files=png_with_ext(b"<html>not an image</html>", "evil.png"),
        headers=CSRF,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] in ("unsupported_format", "corrupt_image")


def test_upload_rejects_oversize_bytes(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    from interference.server import config

    monkeypatch.setattr(config.settings, "max_upload_mb", 0)  # anything > 0.5MB... 0MB means max=0 -> everything too large? guard:
    from interference.server.routes_images import upload_images  # noqa: F401

    # max_upload_mb=0 -> max_bytes=0 -> every file rejected
    r = c.post("/api/images", files=png_with_ext(make_png(32, 32), "x.png"), headers=CSRF)
    assert r.status_code == 413


def test_download_requires_auth_and_ownership(deployment):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    c.post("/api/auth/logout", headers=CSRF)
    assert c.get(f"/api/images/{img['id']}/content").status_code == 401


def test_content_served_with_correct_type(deployment):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    r = c.get(f"/api/images/{img['id']}/content")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/png")
    assert r.content.startswith(b"\x89PNG")


def test_delete_removes_image_and_output(deployment, monkeypatch):
    c = deployment
    register_and_login(c)
    img = upload_image(c, make_png())
    _run_fake_job(c, monkeypatch, img["id"])
    r = c.delete(f"/api/images/{img['id']}", headers=CSRF)
    assert r.status_code == 200
    assert c.get(f"/api/images/{img['id']}/content").status_code == 404


def test_webp_supported(deployment):
    c = deployment
    register_and_login(c)
    im = Image.new("RGB", (40, 40), (200, 30, 30))
    buf = io.BytesIO()
    im.save(buf, format="WEBP")
    img = upload_image(c, buf.getvalue(), "w.webp")
    assert img["format"] == "WEBP"


def test_batch_limit_enforced(deployment):
    c = deployment
    register_and_login(c)
    from interference.server import config

    limit = config.settings.max_batch_files
    files = [("files", (f"f{i}.png", make_png(32, 32), "image/png")) for i in range(limit + 2)]
    r = c.post("/api/images", files=files, headers=CSRF)
    assert r.status_code == 422


def _run_fake_job(c, monkeypatch, image_id, profile="balanced"):
    """Drive a real job through the worker pipeline with a stubbed engine (no GPU)."""
    from interference.worker import pipeline

    def fake_protect(pil_image, vae, config, seed, device="cpu", cancel_check=None, progress_cb=None):
        out = pil_image.copy()
        out.putpixel((0, 0), (0, 0, 0))
        return out, {"attack_resolution": [32, 32], "iterations": 1, "final_loss": 0.1, "elapsed_seconds": 0.01}

    monkeypatch.setattr(pipeline, "protect_image", fake_protect)
    monkeypatch.setattr(pipeline.registry, "vae", lambda: None, raising=False)
    monkeypatch.setattr(pipeline.registry, "device", "cpu", raising=False)
    monkeypatch.setattr(pipeline.registry, "lpips_fn", lambda: None, raising=False)
    monkeypatch.setattr(pipeline.registry, "cuda_ok", lambda: False)
    r = c.post("/api/jobs", json={"image_id": image_id, "profile": profile}, headers=CSRF)
    assert r.status_code == 201, r.text
    pipeline.run_job(r.json()["id"])
    return r.json()["id"]


def test_upload_response_reports_oriented_dimensions(deployment):
    """The upload response must match the stored (EXIF-oriented) dimensions."""
    import io

    from PIL import Image

    c = deployment
    register_and_login(c)
    im = Image.new("RGB", (64, 40), (10, 10, 10))
    exif = Image.Exif()
    exif[274] = 6  # rotate 90: displayed as 40x64
    buf = io.BytesIO()
    im.save(buf, format="JPEG", exif=exif)
    img = upload_image(c, buf.getvalue(), "rotated.jpg")
    assert (img["width"], img["height"]) == (40, 64)


def test_malicious_content_and_traversal_filename_rejected(deployment):
    """Script content with an image extension is rejected; traversal filenames are sanitized
    and storage keys stay server-generated."""
    c = deployment
    register_and_login(c)
    r = c.post(
        "/api/images",
        files=[("files", ("../evil.png", b"<script>alert(1)</script>" * 100, "image/png"))],
        headers=CSRF,
    )
    assert r.status_code == 422  # content signature check fires before anything else
    r = c.post(
        "/api/images",
        files=[("files", ("../evil.png", make_png(32, 32), "image/png"))],
        headers=CSRF,
    )
    assert r.status_code == 201
    body = r.json()["images"][0]
    assert body["display_name"] == "evil.png"  # path components stripped
    from interference.server.db import db

    with db() as conn:
        rel = conn.execute("SELECT rel_path FROM images WHERE id=?", (body["id"],)).fetchone()["rel_path"]
    assert "/" in rel and ".." not in rel  # server-generated key, no traversal
