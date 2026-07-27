"""User repository — data access layer for Auth Service."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user import RefreshToken, Role, User


class UserRepository:
    """Repository pattern: all DB queries for User/Role/RefreshToken."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Role ──────────────────────────────────────────────────────────────────

    async def get_role_by_name(self, name: str) -> Optional[Role]:
        result = await self._db.execute(select(Role).where(Role.name == name))
        return result.scalar_one_or_none()

    async def create_role(self, name: str, description: str = "") -> Role:
        role = Role(name=name, description=description)
        self._db.add(role)
        await self._db.flush()
        return role

    async def get_or_create_role(self, name: str) -> Role:
        role = await self.get_role_by_name(name)
        if not role:
            role = await self.create_role(name)
        return role

    # ── User ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        result = await self._db.execute(
            select(User).options(selectinload(User.role)).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> Optional[User]:
        result = await self._db.execute(
            select(User).options(selectinload(User.role)).where(User.email == email)
        )
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> Optional[User]:
        result = await self._db.execute(
            select(User).options(selectinload(User.role)).where(User.username == username)
        )
        return result.scalar_one_or_none()

    async def email_exists(self, email: str) -> bool:
        result = await self._db.execute(select(User.id).where(User.email == email))
        return result.scalar_one_or_none() is not None

    async def username_exists(self, username: str) -> bool:
        result = await self._db.execute(select(User.id).where(User.username == username))
        return result.scalar_one_or_none() is not None

    async def create_user(
        self,
        email: str,
        username: str,
        hashed_password: str,
        role_id: uuid.UUID,
    ) -> User:
        user = User(
            email=email,
            username=username,
            hashed_password=hashed_password,
            role_id=role_id,
        )
        self._db.add(user)
        await self._db.flush()
        await self._db.refresh(user, ["role"])
        return user

    async def update_login_success(self, user_id: uuid.UUID) -> None:
        await self._db.execute(
            update(User)
            .where(User.id == user_id)
            .values(
                last_login_at=datetime.now(timezone.utc),
                login_attempts=0,
                locked_until=None,
            )
        )

    async def increment_login_attempts(self, user_id: uuid.UUID) -> int:
        result = await self._db.execute(
            select(User.login_attempts).where(User.id == user_id)
        )
        attempts = (result.scalar_one_or_none() or 0) + 1
        await self._db.execute(
            update(User).where(User.id == user_id).values(login_attempts=attempts)
        )
        return attempts

    async def lock_account(self, user_id: uuid.UUID, until: datetime) -> None:
        await self._db.execute(
            update(User).where(User.id == user_id).values(locked_until=until)
        )

    async def update_password(self, user_id: uuid.UUID, hashed_password: str) -> None:
        await self._db.execute(
            update(User).where(User.id == user_id).values(hashed_password=hashed_password)
        )

    # ── Refresh Tokens ────────────────────────────────────────────────────────

    async def create_refresh_token(
        self,
        user_id: uuid.UUID,
        jti: str,
        expires_at: datetime,
        user_agent: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> RefreshToken:
        token = RefreshToken(
            user_id=user_id,
            jti=jti,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        self._db.add(token)
        await self._db.flush()
        return token

    async def get_refresh_token(self, jti: str) -> Optional[RefreshToken]:
        result = await self._db.execute(
            select(RefreshToken).where(RefreshToken.jti == jti, RefreshToken.is_revoked == False)
        )
        return result.scalar_one_or_none()

    async def revoke_refresh_token(self, jti: str) -> None:
        await self._db.execute(
            update(RefreshToken).where(RefreshToken.jti == jti).values(is_revoked=True)
        )

    async def revoke_all_user_tokens(self, user_id: uuid.UUID) -> None:
        await self._db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.is_revoked == False)
            .values(is_revoked=True)
        )
