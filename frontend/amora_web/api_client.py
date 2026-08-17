"""
Thin client the Django frontend uses to talk to the API Gateway.
The frontend NEVER talks to a microservice's database directly - every
call goes through this client to the Gateway's /api/v1/* routes.

Auth tokens are kept server-side in the Django session (not in a JS-readable
cookie), so the browser only ever holds an httponly session cookie.
"""
from __future__ import annotations

import uuid
from typing import Any

import httpx
from django.conf import settings


class ApiError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


def _headers(request) -> dict[str, str]:
    headers = {"X-Correlation-ID": request.session.get("correlation_id") or str(uuid.uuid4())}
    access_token = request.session.get("access_token")
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    return headers


def api_request(request, method: str, path: str, json: dict[str, Any] | None = None, params: dict | None = None) -> Any:
    url = f"{settings.API_GATEWAY_URL}{path}"
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.request(method, url, json=json, params=params, headers=_headers(request))
    except httpx.RequestError as exc:
        raise ApiError(503, "The Amora service is temporarily unavailable. Please try again.") from exc

    if resp.status_code >= 400:
        try:
            detail = resp.json().get("error", {}).get("message") or resp.json().get("detail")
        except Exception:
            detail = resp.text
        raise ApiError(resp.status_code, detail or "Something went wrong")

    if resp.status_code == 204 or not resp.content:
        return None
    return resp.json()
