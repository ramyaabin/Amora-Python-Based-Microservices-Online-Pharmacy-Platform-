"""
Structured JSON logging shared by every Amora service.

Every log line includes: timestamp, service name, level, message,
and (when available) request_id / correlation_id pulled from the
contextvars set by shared.utilities' CorrelationIdMiddleware.

Never log secrets: passwords, tokens, card data, prescription content.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from typing import Any

from shared.utilities import get_correlation_id, get_request_id

_REDACT_KEYS = {"password", "token", "authorization", "card_number", "cvv", "secret"}


class JsonFormatter(logging.Formatter):
    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "service": self.service_name,
            "level": record.levelname,
            "message": record.getMessage(),
        }
        request_id = get_request_id()
        correlation_id = get_correlation_id()
        if request_id:
            payload["request_id"] = request_id
        if correlation_id:
            payload["correlation_id"] = correlation_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        extra = getattr(record, "extra_fields", None)
        if extra:
            for k, v in extra.items():
                if k.lower() not in _REDACT_KEYS:
                    payload[k] = v
        return json.dumps(payload, default=str)


def configure_logging(service_name: str, level: int = logging.INFO) -> logging.Logger:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service_name))
    root.addHandler(handler)
    root.setLevel(level)
    # quiet down noisy third-party loggers
    for noisy in ("uvicorn.access", "sqlalchemy.engine"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return logging.getLogger(service_name)


def log_extra(**fields: Any) -> dict[str, Any]:
    """Usage: logger.info('order created', extra=log_extra(order_id=123))"""
    return {"extra_fields": fields}
