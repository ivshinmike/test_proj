from __future__ import annotations

import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.log_context import get_order_id, get_request_id


class ContextFilter(logging.Filter):
    """Inject correlation ids into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = getattr(record, "request_id", get_request_id())
        record.order_id = getattr(record, "order_id", get_order_id())
        record.audit = getattr(record, "audit", False)
        record.actor_type = getattr(record, "actor_type", None)
        record.action = getattr(record, "action", None)
        record.entity_type = getattr(record, "entity_type", None)
        record.entity_id = getattr(record, "entity_id", None)
        return True


class JsonFormatter(logging.Formatter):
    """Format logs as JSON objects for ELK/Grafana ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "order_id": getattr(record, "order_id", "-"),
            "audit": getattr(record, "audit", False),
        }

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if getattr(record, "actor_type", None):
            payload["actor_type"] = record.actor_type
        if getattr(record, "action", None):
            payload["action"] = record.action
        if getattr(record, "entity_type", None):
            payload["entity_type"] = record.entity_type
        if getattr(record, "entity_id", None):
            payload["entity_id"] = record.entity_id

        return json.dumps(payload, ensure_ascii=False)


def setup_logging() -> None:
    """Configure console and file logging for the backend."""
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    log_format = os.getenv("LOG_FORMAT", "json").lower()

    project_root = Path(__file__).resolve().parents[2]
    log_file = os.getenv("LOG_FILE_PATH", "logs/backend.log")
    log_path = project_root / log_file
    log_path.parent.mkdir(parents=True, exist_ok=True)
    audit_log_file = os.getenv("AUDIT_LOG_FILE_PATH", "logs/audit.log")
    audit_log_path = project_root / audit_log_file
    audit_log_path.parent.mkdir(parents=True, exist_ok=True)

    if log_format == "json":
        formatter: logging.Formatter = JsonFormatter(datefmt="%Y-%m-%d %H:%M:%S")
    else:
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | request_id=%(request_id)s | order_id=%(order_id)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    context_filter = ContextFilter()

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(context_filter)

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(context_filter)

    audit_handler = RotatingFileHandler(
        audit_log_path,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    audit_handler.setLevel(level)
    audit_handler.setFormatter(formatter)
    audit_handler.addFilter(context_filter)

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    audit_logger = logging.getLogger("audit")
    audit_logger.setLevel(level)
    audit_logger.handlers.clear()
    audit_logger.addHandler(audit_handler)
    audit_logger.propagate = False

    logging.getLogger("uvicorn.access").setLevel(level)
    logging.getLogger("uvicorn.error").setLevel(level)
    logging.getLogger(__name__).info(
        "Logging configured. Level=%s Format=%s File=%s AuditFile=%s",
        level_name,
        log_format,
        log_path,
        audit_log_path,
    )
