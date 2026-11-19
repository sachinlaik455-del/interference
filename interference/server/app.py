"""FastAPI application factory."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import db, init_db, utcnow
from .errors import ApiError, install_error_handlers
from .routes_auth import router as auth_router
from .routes_images import router as images_router
from .routes_jobs import router as jobs_router
from .storage import init_storage


def create_app() -> FastAPI:
    init_db()
    init_storage()
    app = FastAPI(title="Interference API", version="0.1.0", docs_url=None, redoc_url=None)

    # CORS is narrow by default: the SPA is same-origin, so no browser cross-origin
    # access is needed. Set INTERFERENCE_ALLOWED_ORIGINS only for separate origins.
    allowed = [
        o.strip() for o in __import__("os").environ.get("INTERFERENCE_ALLOWED_ORIGINS", "").split(",") if o.strip()
    ]
    if "*" in allowed:
        raise RuntimeError("INTERFERENCE_ALLOWED_ORIGINS=* is not permitted with credentialed cookies; "
                           "list explicit origins.")  # prevents echoing any origin with credentials
    if allowed:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=allowed,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["X-Requested-With", "Content-Type"],
        )

    install_error_handlers(app)
    app.include_router(auth_router)
    app.include_router(images_router)
    app.include_router(jobs_router)

    @app.get("/api/health")
    def health():
        checks = {"database": False, "storage": False, "worker_alive": False, "queue_depth": 0}
        try:
            with db() as conn:
                conn.execute("SELECT 1")
                checks["database"] = True
                row = conn.execute("SELECT * FROM worker_status WHERE id=1").fetchone()
                if row and row["heartbeat_at"]:
                    from datetime import datetime

                    age = (datetime.now(utcnow_tz()) - datetime.fromisoformat(row["heartbeat_at"])).total_seconds()
                    checks["worker_alive"] = age < 120
                checks["queue_depth"] = conn.execute(
                    "SELECT COUNT(*) AS n FROM jobs WHERE status='queued'"
                ).fetchone()["n"]
        except Exception:
            pass
        try:
            probe = settings.storage_dir / ".probe"
            probe.write_text("ok")
            probe.unlink()
            checks["storage"] = True
        except Exception:
            pass
        status = 200 if checks["database"] and checks["storage"] else 503
        from fastapi.responses import JSONResponse

        return JSONResponse(content={"status": "ok" if status == 200 else "degraded", "checks": checks},
                            status_code=status)

    dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="spa")
    return app


def utcnow_tz():
    from datetime import timezone

    return timezone.utc


_ = ApiError  # re-exported for tests
