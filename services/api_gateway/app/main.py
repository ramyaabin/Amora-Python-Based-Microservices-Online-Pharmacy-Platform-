"""
Amora API Gateway.

Responsibilities ONLY:
  - single public entry point (/api/v1/*)
  - route requests to the correct upstream microservice
  - validate JWTs (reject early on bad/missing tokens for protected routes)
  - attach/propagate correlation IDs
  - rate limiting
  - normalize upstream errors into a consistent envelope
  - expose aggregate /health

It must NEVER contain business logic belonging to a service (order totals,
prescription rules, pricing, etc all live in their owning service).
"""
import logging

import httpx
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse

from app.config import ROUTE_TABLE, PUBLIC_PATH_PREFIXES, AUTH_SERVICE_URL, MEDICINE_SERVICE_URL, CART_SERVICE_URL, INVENTORY_SERVICE_URL, ORDER_SERVICE_URL, PRESCRIPTION_SERVICE_URL, PAYMENT_SERVICE_URL, DELIVERY_SERVICE_URL
from app.rate_limit import check_rate_limit
from shared.authentication import decode_token
from shared.logging import configure_logging
from shared.utilities import CorrelationIdMiddleware, CORRELATION_HEADER, REQUEST_ID_HEADER

SERVICE_NAME = "api_gateway"
logger = configure_logging(SERVICE_NAME)

app = FastAPI(title="Amora API Gateway", version="1.0.0")
app.add_middleware(CorrelationIdMiddleware, service_name=SERVICE_NAME)

HOP_BY_HOP_HEADERS = {"connection", "keep-alive", "transfer-encoding", "content-encoding", "content-length"}


def _is_public(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in PUBLIC_PATH_PREFIXES)


def _resolve_upstream(path: str) -> str | None:
    for prefix, base_url in ROUTE_TABLE.items():
        if path.startswith(prefix):
            return base_url
    return None


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message}})


@app.api_route("/api/v1/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def gateway_proxy(full_path: str, request: Request):
    path = f"/api/v1/{full_path}"
    upstream_base = _resolve_upstream(path)
    if upstream_base is None:
        return _error(status.HTTP_404_NOT_FOUND, "route_not_found", f"No service is registered for {path}")

    # --- rate limiting ---
    client_key = request.headers.get("Authorization", request.client.host if request.client else "anonymous")
    if not await check_rate_limit(client_key):
        return _error(status.HTTP_429_TOO_MANY_REQUESTS, "rate_limited", "Too many requests, slow down")

    # --- auth validation (gateway does a cheap early-reject; upstream still enforces its own rules) ---
    if not _is_public(path):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return _error(status.HTTP_401_UNAUTHORIZED, "missing_token", "Authorization Bearer token required")
        try:
            decode_token(auth_header.removeprefix("Bearer "))
        except Exception:
            return _error(status.HTTP_401_UNAUTHORIZED, "invalid_token", "Invalid or expired token")

    # --- proxy the request downstream, propagating correlation/request ids ---
    body = await request.body()
    outbound_headers = {
        k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")
    }
    outbound_headers[CORRELATION_HEADER] = request.headers.get(CORRELATION_HEADER, "")

    upstream_url = f"{upstream_base}{path}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            upstream_response = await client.request(
                request.method,
                upstream_url,
                params=request.query_params,
                headers=outbound_headers,
                content=body,
            )
    except httpx.RequestError:
        logger.exception("upstream request failed", extra={"extra_fields": {"upstream_url": upstream_url}})
        return _error(status.HTTP_502_BAD_GATEWAY, "upstream_unavailable", "Upstream service is unavailable")

    response_headers = {
        k: v for k, v in upstream_response.headers.items() if k.lower() not in HOP_BY_HOP_HEADERS
    }
    return Response(
        content=upstream_response.content,
        status_code=upstream_response.status_code,
        headers=response_headers,
        media_type=upstream_response.headers.get("content-type"),
    )


@app.get("/health")
async def health():
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/ready")
async def ready():
    """Aggregate readiness: pings each registered upstream's /health."""
    results = {}
    async with httpx.AsyncClient(timeout=2.0) as client:
        for name, base_url in {
            "auth_service": AUTH_SERVICE_URL,
            "medicine_service": MEDICINE_SERVICE_URL,
            "cart_service": CART_SERVICE_URL,
            "inventory_service": INVENTORY_SERVICE_URL,
            "order_service": ORDER_SERVICE_URL,
            "prescription_service": PRESCRIPTION_SERVICE_URL,
            "payment_service": PAYMENT_SERVICE_URL,
            "delivery_service": DELIVERY_SERVICE_URL,
        }.items():
            try:
                resp = await client.get(f"{base_url}/health")
                results[name] = resp.status_code == 200
            except httpx.RequestError:
                results[name] = False
    overall_ok = all(results.values())
    return JSONResponse(
        status_code=200 if overall_ok else 503,
        content={"status": "ready" if overall_ok else "degraded", "upstreams": results},
    )
