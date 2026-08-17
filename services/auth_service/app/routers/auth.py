import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User, RefreshToken
from app.schemas import RegisterRequest, LoginRequest, RefreshRequest, TokenResponse, UserResponse
from shared.authentication import (
    Role,
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    CurrentUser,
)
from shared.events import publish_event
from shared.utilities import get_correlation_id

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
logger = logging.getLogger("auth_service")


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User).where(User.email == payload.email))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    # Security: never let the client self-assign PHARMACIST/ADMIN at signup.
    # Staff accounts are provisioned separately by an existing admin.
    role = Role.CUSTOMER

    user = User(email=payload.email, hashed_password=hash_password(payload.password), role=role)
    db.add(user)
    await db.commit()
    await db.refresh(user)

    try:
        await publish_event(
            "user.registered",
            {"user_id": user.id, "email": user.email},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        # Don't fail registration if the broker is briefly unavailable;
        # in production this would go through an outbox pattern instead.
        logger.exception("failed to publish user.registered event")

    return user


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == payload.email))
    if not user or not verify_password(payload.password, user.hashed_password) or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    access = create_access_token(user.id, user.email, user.role)
    refresh = create_refresh_token(user.id, user.email, user.role)
    db.add(RefreshToken(user_id=user.id, token=refresh))
    await db.commit()
    return TokenResponse(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    claims = decode_token(payload.refresh_token)
    if claims.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token required")

    stored = await db.scalar(select(RefreshToken).where(RefreshToken.token == payload.refresh_token))
    if not stored or stored.revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked or unknown")

    user = await db.get(User, claims["sub"])
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    access = create_access_token(user.id, user.email, user.role)
    new_refresh = create_refresh_token(user.id, user.email, user.role)
    stored.revoked = True
    db.add(RefreshToken(user_id=user.id, token=new_refresh))
    await db.commit()
    return TokenResponse(access_token=access, refresh_token=new_refresh)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    stored = await db.scalar(select(RefreshToken).where(RefreshToken.token == payload.refresh_token))
    if stored:
        stored.revoked = True
        await db.commit()
    return None


@router.get("/me", response_model=UserResponse)
async def me(current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    user = await db.get(User, current.id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user
