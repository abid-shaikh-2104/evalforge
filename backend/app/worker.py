"""Background worker entrypoint.

Polls the configured queue backend (PostgreSQL by default, or SQS notifications
that still resolve to PostgreSQL job rows) and processes document ingestion and
experiment jobs. The loop is resilient to transient failures; individual jobs
record their own errors and are retried with backoff until their attempt limit
is reached.
"""

from __future__ import annotations

import logging
import signal
import threading

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.jobs.runner import run_next_job
from app.storage import get_storage

logger = logging.getLogger("app.worker")

_stop = threading.Event()


def _request_shutdown(signum: int, _frame: object) -> None:
    logger.info("Received signal %s, shutting down worker", signum)
    _stop.set()


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    signal.signal(signal.SIGTERM, _request_shutdown)
    signal.signal(signal.SIGINT, _request_shutdown)

    storage = get_storage()
    session_factory = get_session_factory()

    logger.info(
        "Worker started (environment=%s, queue_backend=%s). Polling every %.1fs.",
        settings.environment,
        settings.queue_backend,
        settings.job_poll_interval_seconds,
    )

    while not _stop.is_set():
        processed = False
        try:
            with session_factory() as db:
                processed = run_next_job(db, storage=storage)
        except Exception:  # noqa: BLE001 - keep the worker alive
            logger.exception("Worker iteration failed")

        if not processed:
            _stop.wait(timeout=settings.job_poll_interval_seconds)

    logger.info("Worker stopped cleanly")


if __name__ == "__main__":
    main()
