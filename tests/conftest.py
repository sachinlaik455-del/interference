"""Shared fixtures: isolated temp deployment, test client, a real test image."""
import io
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CSRF = {"X-Requested-With": "XMLHttpRequest"}


@pytest.fixture()
def deployment(tmp_path, monkeypatch):
    """Isolated data dir + fresh app per test (mutates the settings singleton, restores after)."""
    from interference.server import app as app_mod
    from interference.server import config

    s = config.settings
    data_dir = tmp_path / "data"
    monkeypatch.setattr(s, "data_dir", data_dir, raising=False)
    monkeypatch.setattr(s, "storage_dir", data_dir / "storage", raising=False)
    monkeypatch.setattr(s, "db_path", data_dir / "interference.db", raising=False)
    monkeypatch.setattr(s, "log_path", data_dir / "interference.log", raising=False)

    from interference.server import ratelimit

    ratelimit.reset_rate_limits()

    app = app_mod.create_app()
    from fastapi.testclient import TestClient

    client = TestClient(app)
    yield client
    client.close()


def make_png(width=64, height=48, color=(120, 90, 200)) -> bytes:
    from PIL import Image

    im = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def make_jpeg(width=64, height=48) -> bytes:
    from PIL import Image

    im = Image.new("RGB", (width, height), (30, 144, 90))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def register_and_login(client, email="user@example.com", password="longpassword1"):
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def upload_image(client, data: bytes, name="photo.png"):
    r = client.post(
        "/api/images",
        files={"files": (name, data, "image/png")},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert r.status_code == 201, r.text
    return r.json()["images"][0]
