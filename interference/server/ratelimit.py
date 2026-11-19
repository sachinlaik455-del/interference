"""In-process sliding-window rate limits. Resets on restart; acceptable for a single-node deployment."""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_lock = threading.Lock()
_events: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(bucket: str, identifier: str, max_events: int, window_seconds: int) -> None:
    key = f"{bucket}:{identifier}"
    now = time.monotonic()
    with _lock:
        q = _events[key]
        while q and q[0] < now - window_seconds:
            q.popleft()
        if len(q) >= max_events:
            raise HTTPException(
                status_code=429,
                detail={"code": "rate_limited", "message": "Too many requests. Try again later."},
            )
        q.append(now)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def reset_rate_limits() -> None:
    with _lock:
        _events.clear()


def enforce(request: Request, bucket: str, limits: tuple[int, int], by_user: str | None = None) -> None:
    identifier = by_user or client_ip(request)
    rate_limit(bucket, identifier, limits[0], limits[1])
