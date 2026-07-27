"""Auth Service API endpoints — v1."""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, get_current_user_payload, get_redis
from app.core.security import get_public_key_pem
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    PublicKeyResponse,
    RefreshTokenRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserResponse,
)
from app.services.auth_service import AuthService
from shopwave_shared.exceptions.base import ShopWaveException
from shopwave_shared.redis.client import RedisClient

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _get_auth_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[RedisClient, Depends(get_redis)],
) -> AuthService:
    return AuthService(db=db, redis=redis)


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request_body: RegisterRequest,
    svc: Annotated[AuthService, Depends(_get_auth_service)],
) -> RegisterResponse:
    """Register a new user account."""
    return await svc.register(request_body)


@router.post("/login", response_model=LoginResponse)
async def login(
    request_body: LoginRequest,
    request: Request,
    svc: Annotated[AuthService, Depends(_get_auth_service)],
) -> LoginResponse:
    """Authenticate and receive JWT access + refresh tokens."""
    return await svc.login(
        request_body,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    request_body: RefreshTokenRequest,
    svc: Annotated[AuthService, Depends(_get_auth_service)],
) -> TokenResponse:
    """Exchange a valid refresh token for a new access + refresh token pair."""
    return await svc.refresh(request_body)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: Annotated[dict, Depends(get_current_user_payload)],
    svc: Annotated[AuthService, Depends(_get_auth_service)],
    request: Request,
) -> None:
    """Invalidate the current access token and refresh token."""
    body: dict[str, Any] = {}
    try:
        body = await request.json()
    except Exception:
        pass
    await svc.logout(
        access_jti=payload["jti"],
        refresh_token=body.get("refresh_token"),
    )


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user=Depends(get_current_user),
) -> UserResponse:
    """Get the currently authenticated user's profile."""
    return current_user  # type: ignore[return-value]


@router.get("/public-key", response_model=PublicKeyResponse, include_in_schema=False)
async def public_key() -> PublicKeyResponse:
    """Expose RSA public key for Gateway JWT verification (internal endpoint)."""
    return PublicKeyResponse(public_key=get_public_key_pem(), algorithm="RS256")
