"""Dev launcher: starts the API server and the GPU worker in one console.

Production: run them as two processes (see docs/deployment.md).
  python -m uvicorn interference.server.app:create_app --factory --host 127.0.0.1 --port 8734
  python -m interference.worker.main
"""
import multiprocessing
import sys

import uvicorn

from interference.server.config import settings


def serve() -> None:
    uvicorn.run(
        "interference.server.app:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        log_level="warning",
    )


def work() -> None:
    from interference.worker.main import main

    main()


if __name__ == "__main__":
    multiprocessing.freeze_support()  # Windows spawn safety
    if "--worker" in sys.argv:
        work()
    else:
        p = multiprocessing.Process(target=work, daemon=True)
        p.start()
        try:
            serve()
        finally:
            p.terminate()
