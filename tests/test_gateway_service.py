"""Integration tests for API Gateway routing and health checks."""
from __future__ import annotations

import httpx
import pytest

GATEWAY_URL = "http://localhost:8000"
NGINX_URL = "http://localhost"


@pytest.mark.asyncio
async def test_gateway_health():
    """Verify Gateway health endpoint via NGINX returns HTTP 200."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{NGINX_URL}/health")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "gateway-service"
        assert data["status"] in ("healthy", "degraded")


@pytest.mark.asyncio
async def test_nginx_frontend_proxy():
    """Verify NGINX proxy routes root URL to frontend SPA."""
    async with httpx.AsyncClient() as client:
        response = await client.get(NGINX_URL)
        assert response.status_code == 200
        assert "text/html" in response.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_protected_route_without_token():
    """Verify protected endpoints return 401 Unauthorized without JWT."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{GATEWAY_URL}/api/v1/users/me")
        assert response.status_code == 401
