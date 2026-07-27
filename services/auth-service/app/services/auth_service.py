"""Auth business logic — registration, login, token refresh, logout."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RefreshTokenRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)
from shopwave_shared.exceptions.base import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from shopwave_shared.redis.client import RedisClient

settings = get_settings()
logger = logging.getLogger(__name__)


class AuthService:
    """Core authentication business logic."""

    def __init__(self, db: AsyncSession, redis: RedisClient) -> None:
        self._repo = UserRepository(db)
        self._redis = redis

    # ── Registration ──────────────────────────────────────────────────────────

    async def register(self, request: RegisterRequest) -> RegisterResponse:
        if await self._repo.email_exists(request.email):
            raise ConflictError("An account with this email already exists.")
        if await self._repo.username_exists(request.username):
            raise ConflictError("This username is already taken.")

        role = await self._repo.get_or_create_role(request.role)
        hashed = hash_password(request.password)
        user = await self._repo.create_user(
            email=request.email,
            username=request.username,
            hashed_password=hashed,
            role_id=role.id,
        )

        tokens = await self._issue_tokens(user)
        logger.info("User registered", extra={"user_id": str(user.id), "email": user.email})

        return RegisterResponse(user=user, tokens=tokens)  # type: ignore[arg-type]

    # ── Login ─────────────────────────────────────────────────────────────────

    async def login(
        self,
        request: LoginRequest,
        user_agent: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> LoginResponse:
        user = await self._repo.get_by_email(request.email)
        if not user:
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise ForbiddenError("Account is deactivated.")

        # Account lockout check
        if user.locked_until and user.locked_until > datetime.now(timezone.utc):
            remaining = int((user.locked_until - datetime.now(timezone.utc)).total_seconds() / 60)
            raise ForbiddenError(f"Account locked. Try again in {remaining} minutes.")

        if not verify_password(request.password, user.hashed_password):
            attempts = await self._repo.increment_login_attempts(user.id)
            if attempts >= settings.MAX_LOGIN_ATTEMPTS:
                lock_until = datetime.now(timezone.utc) + timedelta(minutes=settings.LOCKOUT_DURATION_MINUTES)
                await self._repo.lock_account(user.id, lock_until)
                raise ForbiddenError(f"Too many failed attempts. Account locked for {settings.LOCKOUT_DURATION_MINUTES} minutes.")
            raise UnauthorizedError("Invalid email or password.")

        await self._repo.update_login_success(user.id)
        tokens = await self._issue_tokens(user, user_agent=user_agent, ip_address=ip_address)
        logger.info("User logged in", extra={"user_id": str(user.id)})
        return LoginResponse(user=user, tokens=tokens)  # type: ignore[arg-type]

    # ── Token Refresh ─────────────────────────────────────────────────────────

    async def refresh(self, request: RefreshTokenRequest) -> TokenResponse:
        try:
            payload = decode_token(request.refresh_token)
        except JWTError:
            raise UnauthorizedError("Invalid or expired refresh token.")

        if payload.get("type") != "refresh":
            raise UnauthorizedError("Invalid token type.")

        jti = payload.get("jti")
        user_id = payload.get("sub")

        if await self._redis.is_token_blacklisted(jti):
            raise UnauthorizedError("Refresh token has been revoked.")

        db_token = await self._repo.get_refresh_token(jti)
        if not db_token:
            raise UnauthorizedError("Refresh token not found or already revoked.")

        user = await self._repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise UnauthorizedError("User not found or inactive.")

        # Rotate: revoke old, issue new
        await self._repo.revoke_refresh_token(jti)
        await self._redis.blacklist_token(jti, ttl=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400)

        return await self._issue_tokens(user)

    # ── Logout ────────────────────────────────────────────────────────────────

    async def logout(self, access_jti: str, refresh_token: Optional[str] = None) -> None:
        # Blacklist the access token until it naturally expires
        await self._redis.blacklist_token(
            access_jti, ttl=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )
        if refresh_token:
            try:
                payload = decode_token(refresh_token)
                jti = payload.get("jti")
                if jti:
                    await self._repo.revoke_refresh_token(jti)
                    await self._redis.blacklist_token(jti, ttl=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400)
            except JWTError:
                pass  # Token already invalid, ignore

    # ── Internal helpers ──────────────────────────────────────────────────────

    async def _issue_tokens(
        self,
        user: User,
        user_agent: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> TokenResponse:
        access_token, _ = create_access_token(
            user_id=str(user.id),
            email=user.email,
            role=user.role.name,
        )
        refresh_token, refresh_jti = create_refresh_token(user_id=str(user.id))

        expires_at = datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
        await self._repo.create_refresh_token(
            user_id=user.id,
            jti=refresh_jti,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
