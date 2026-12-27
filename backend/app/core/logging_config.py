"""Structured logging. JSON lines (Cloud Logging friendly) with a per-request request_id."""

import logging
import sys
from contextvars import ContextVar

from pythonjsonlogger.json import JsonFormatter

from app.core.config import settings

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)

_TEXT_FORMAT = "%(asctime)s %(levelname)s [%(name)s] [%(request_id)s] %(message)s"
_JSON_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s %(request_id)s"


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get() or "-"
        record.__dict__.pop("color_message", None)  # uvicorn's ANSI duplicate of the message
        return True


def _build_formatter() -> logging.Formatter:
    if not settings.LOG_JSON:
        return logging.Formatter(_TEXT_FORMAT)
    # 'severity' is the field Google Cloud Logging uses for log level.
    return JsonFormatter(_JSON_FORMAT, rename_fields={"levelname": "severity", "asctime": "timestamp"})


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_build_formatter())
    handler.addFilter(_RequestIdFilter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.LOG_LEVEL.upper())

    # Route uvicorn logs through the same handler; drop its duplicate access log
    # (our middleware emits a structured access log line instead).
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    for noisy in ("httpx", "httpcore", "sentence_transformers", "transformers", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
