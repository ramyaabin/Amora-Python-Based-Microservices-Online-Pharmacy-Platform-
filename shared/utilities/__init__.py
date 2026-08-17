"""
Cross-cutting utilities shared by every Amora service:
- correlation ID / request ID propagation
- FastAPI middleware to read/generate these ids on every request
- a small httpx helper that forwards the correlation id downstream
"""
from __future__ import annotations

import contextvars
import time
import uuid
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
_correlation_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("correlation_id", default=None)

CORRELATION_HEADER = "X-Correlation-ID"
REQUEST_ID_HEADER = "X-Request-ID"


def get_request_id() -> str | None:
    return _request_id_ctx.get()


def get_correlation_id() -> str | None:
    return _correlation_id_ctx.get()


def propagated_headers() -> dict[str, str]:
    """Headers to attach when this service calls another service downstream."""
    headers = {}
    if (cid := get_correlation_id()):
        headers[CORRELATION_HEADER] = cid
    if (rid := get_request_id()):
        headers[REQUEST_ID_HEADER] = rid
    return headers


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """
    Reads X-Correlation-ID from the incoming request (set by the API Gateway),
    or generates one if missing (e.g. gateway itself, or direct service calls
    during local dev/tests). Always generates a fresh per-request X-Request-ID.
    Also logs latency + status for every request in structured form.
    """

    def __init__(self, app, service_name: str):
        super().__init__(app)
        self.service_name = service_name

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        import logging

        logger = logging.getLogger(self.service_name)

        correlation_id = request.headers.get(CORRELATION_HEADER) or str(uuid.uuid4())
        request_id = str(uuid.uuid4())
        corr_token = _correlation_id_ctx.set(correlation_id)
        req_token = _request_id_ctx.set(request_id)

        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled exception processing request")
            raise
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "%s %s completed",
                request.method,
                request.url.path,
                extra={
                    "extra_fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "latency_ms": latency_ms,
                    }
                },
            )
            _correlation_id_ctx.reset(corr_token)
            _request_id_ctx.reset(req_token)

        response.headers[CORRELATION_HEADER] = correlation_id
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
