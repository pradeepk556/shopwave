"""Integration tests for Auth Service endpoints."""
from __future__ import annotations

import uuid

import httpx
import pytest

BASE_URL = "http://localhost:8000/api/v1/auth"


@pytest.mark.asyncio
async def test_get_public_key():
    """Verify RSA public key endpoint returns a valid PEM string."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/public-key")
        assert response.status_code == 200
        data = response.json()
        assert "public_key" in data
        assert "BEGIN PUBLIC KEY" in data["public_key"]


@pytest.mark.asyncio
async def test_register_and_login_flow():
    """Test full registration and login authentication flow."""
    unique_user = f"user_{uuid.uuid4().hex[:8]}"
    email = f"{unique_user}@example.com"
    password = "TestUser123!"

    async with httpx.AsyncClient() as client:
        # 1. Register
        reg_resp = await client.post(
            f"{BASE_URL}/register",
            json={
                "email": email,
                "username": unique_user,
                "password": password,
                "role": "customer",
            },
        )
        assert reg_resp.status_code == 201
        reg_data = reg_resp.json()
        assert reg_data["user"]["email"] == email
        assert "tokens" in reg_data
        assert "access_token" in reg_data["tokens"]

        # 2. Login
        login_resp = await client.post(
            f"{BASE_URL}/login",
            json={
                "email": email,
                "password": password,
            },
        )
        assert login_resp.status_code == 200
        login_data = login_resp.json()
        assert login_data["user"]["email"] == email
        assert "access_token" in login_data["tokens"]
        assert "refresh_token" in login_data["tokens"]


@pytest.mark.asyncio
async def test_login_invalid_password():
    """Verify login fails with HTTP 401 on incorrect password."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BASE_URL}/login",
            json={
                "email": "admin@shopwave.com",
                "password": "WrongPassword123!",
            },
        )
        assert response.status_code == 401
