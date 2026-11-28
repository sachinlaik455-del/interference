"""FastAPI application factory."""
import os
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .db import db, init_db
from .errors import install_error_handlers
from .routes_auth import router as auth_router
from .routes_images import router as images_router
from .routes_jobs import router as jobs_router
from .routes_public import router as public_router
from .storage import init_storage


def create_app() -> FastAPI:
    init_db()
    init_storage()
    app = FastAPI(title="Image Card API", version="0.2.0", docs_url=None, redoc_url=None)

    # CORS is narrow by default: the SPA is same-origin, so no browser cross-origin
    # access is needed. Set INTERFERENCE_ALLOWED_ORIGINS only for separate origins.
    allowed = [o.strip() for o in os.environ.get("INTERFERENCE_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if "*" in allowed:
        # Would echo any origin together with credentialed cookies.
        raise RuntimeError("INTERFERENCE_ALLOWED_ORIGINS=* is not permitted; list explicit origins.")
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
    app.include_router(public_router)

    @app.get("/api/health")
    def health():
        checks = {"database": False, "storage": False, "worker_alive": False, "queue_depth": 0}
        try:
            with db() as conn:
                conn.execute("SELECT 1")
                checks["database"] = True
                row = conn.execute("SELECT * FROM worker_status WHERE id=1").fetchone()
                if row and row["heartbeat_at"]:
                    age = (datetime.now(UTC) - datetime.fromisoformat(row["heartbeat_at"])).total_seconds()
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
        ok = checks["database"] and checks["storage"]
        return JSONResponse(
            content={"status": "ok" if ok else "degraded", "checks": checks},
            status_code=200 if ok else 503,
        )

    dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if dist.exists():
        from fastapi.responses import FileResponse

        index_file = dist / "index.html"

        @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
        async def spa_fallback(full_path: str):
            # Registered after the /api routers, so API wins; everything else is the SPA.
            if full_path.startswith("api/"):
                return JSONResponse(
                    status_code=404,
                    content={"error": {"code": "not_found", "message": "Not found."}},
                )
            candidate = (dist / full_path).resolve() if full_path else index_file
            try:
                candidate.relative_to(dist.resolve())
            except ValueError:
                candidate = index_file  # traversal attempt: serve the app shell
            if candidate.is_file():
                response = FileResponse(candidate)
                if full_path.startswith("assets/"):
                    # Vite emits content-hashed filenames — cache forever.
                    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                return response
            return FileResponse(index_file)

    return app
