"""Single-job child process: runs one job and exits.

Started by worker.main._run_job_isolated with a hard timeout. All state
transitions go through the shared database, exactly as in-process execution.
"""
import sys

from ..server.db import init_db
from .pipeline import run_job


def main() -> None:
    init_db()
    run_job(sys.argv[1])


if __name__ == "__main__":
    main()
