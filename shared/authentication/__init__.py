"""
JWT issuing/validation and password hashing shared by every Amora service.

Design:
- Auth Service is the ONLY service that issues tokens (has the private/signing
  secret and talks to the user store).
- Every other service only *validates* tokens using the shared signing secret
  (in a real deployment this would be an RS256 public key fetched from a JWKS
  endpoint; for this portfolio demo we use a shared HS256 secret via env var
  to keep local dev simple while still never trusting client-supplied user ids).
- Services must NEVER trust a user id supplied directly by the browser/body;
  identity always comes from the validated JWT.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel

JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-insecure-secret-change-me")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TTL_MINUTES = 30
REFRESH_TOKEN_TTL_DAYS = 14

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_bearer_scheme = HTTPBearer(auto_error=False)


class Role(str, Enum):
    CUSTOMER = "CUSTOMER"
    PHARMACIST = "PHARMACIST"
    ADMIN = "ADMIN"


class TokenPayload(BaseModel):
    sub: str  # user id
    email: str
    role: Role
    type: str  # "access" | "refresh"
    exp: datetime
    iat: datetime


class CurrentUser(BaseModel):
    id: str
    email: str
    role: Role


def hash_password(plain: str) -> str:
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return _pwd_context.verify(plain, hashed)


def _create_token(user_id: str, email: str, role: Role, token_type: str, ttl: timedelta) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role.value,
        "type": token_type,
        "iat": now,
        "exp": now + ttl,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_access_token(user_id: str, email: str, role: Role) -> str:
    return _create_token(user_id, email, role, "access", timedelta(minutes=ACCESS_TOKEN_TTL_MINUTES))


def create_refresh_token(user_id: str, email: str, role: Role) -> str:
    return _create_token(user_id, email, role, "refresh", timedelta(days=REFRESH_TOKEN_TTL_DAYS))


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> CurrentUser:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Access token required")
    return CurrentUser(id=payload["sub"], email=payload["email"], role=Role(payload["role"]))


def require_roles(*allowed: Role):
    async def _checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user
    return _checker


SERVICE_ACCOUNT_ID = "system"
SERVICE_ACCOUNT_EMAIL = "system@amora.internal"


def create_service_token() -> str:
    """
    Short-lived token for backend-initiated (event-driven) service-to-service
    calls that have no end-user HTTP request to forward a bearer token from -
    e.g. a RabbitMQ consumer continuing the order saga after an async
    pharmacist approval, where there's no browser request in flight at all.

    Signed with the same shared secret every service already validates
    against, so it's accepted anywhere get_current_user()/require_roles()
    are used, with role=ADMIN (broadest internal privilege).

    Roadmap: this is a deliberately minimal stand-in for real workload
    identity (mTLS / SPIFFE / per-service credentials) - scoped only to
    internal consumers that already know exactly which resource (order_id,
    prescription_id, ...) they're acting on, never used to impersonate an
    arbitrary customer's "list my own records" endpoints.
    """
    return create_access_token(SERVICE_ACCOUNT_ID, SERVICE_ACCOUNT_EMAIL, Role.ADMIN)
