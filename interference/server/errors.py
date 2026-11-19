"""Structured errors, request IDs, and JSON-line logging. No stack traces or raw image data reach clients."""
import json
import logging
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from .config import settings


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message


def setup_logging() -> logging.Logger:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("interference")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(settings.log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(console)
    return logger


log = setup_logging()


def log_event(event: str, **fields) -> None:
    log.info(json.dumps({"event": event, **fields}, default=str))


def install_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        try:
            response = await call_next(request)
        except Exception as exc:
            import traceback

            log_event(
                "http_error",
                request_id=request_id,
                path=request.url.path,
                method=request.method,
                error_type=type(exc).__name__,
                trace=traceback.format_exc()[-2000:],
            )
            return JSONResponse(
                status_code=500,
                content={"error": {"code": "internal_error", "message": "Internal server error."}},
                headers={"X-Request-Id": request_id},
            )
        response.headers["X-Request-Id"] = request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException):
        detail = exc.detail
        if isinstance(detail, dict):
            body = {"error": detail}
        else:
            body = {"error": {"code": "error", "message": str(detail)}}
        return JSONResponse(status_code=exc.status_code, content=body)
