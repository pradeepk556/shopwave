"""Integration tests for Product Service endpoints."""
from __future__ import annotations

import httpx
import pytest

BASE_URL = "http://localhost:8000/api/v1/products"


@pytest.mark.asyncio
async def test_get_products_list():
    """Verify paginated product list returns seeded items."""
    async with httpx.AsyncClient() as client:
        response = await client.get(BASE_URL)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert data["total"] >= 8
        assert len(data["items"]) > 0


@pytest.mark.asyncio
async def test_get_product_by_category():
    """Verify product filtering by category."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}?category=Electronics")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        for item in data["items"]:
            assert item["category"] == "Electronics"


@pytest.mark.asyncio
async def test_get_single_product():
    """Verify fetching a single product by ID."""
    known_id = "a0000000-0000-0000-0000-000000000001"
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/{known_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == known_id
        assert data["name"] == "Wireless Noise-Canceling Headphones"
        assert float(data["price"]) == 299.99


@pytest.mark.asyncio
async def test_get_nonexistent_product():
    """Verify HTTP 404 for unknown product ID."""
    fake_id = "b0000000-0000-0000-0000-000000000099"
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/{fake_id}")
        assert response.status_code == 404
