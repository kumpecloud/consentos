"""Tests for CORS headers on registered site domains."""

from collections.abc import Iterator

import pytest
from httpx import ASGITransport, AsyncClient

from src.main import create_app
from src.services import cors as cors_service


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def registered_domains(monkeypatch: pytest.MonkeyPatch) -> Iterator[set[str]]:
    domains: set[str] = set()

    async def lookup(origin: str, static_origins: list[str]) -> bool:
        return cors_service.is_origin_allowed(origin, static_origins, domains)

    monkeypatch.setattr("src.middleware.cors.origin_is_allowed", lookup)
    yield domains


class TestDynamicCors:
    @pytest.mark.asyncio
    async def test_static_admin_origin_is_allowed(self, client: AsyncClient):
        resp = await client.get("/health", headers={"Origin": "http://localhost:5173"})
        assert resp.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert resp.headers["access-control-allow-credentials"] == "true"

    @pytest.mark.asyncio
    async def test_registered_site_is_allowed(
        self, client: AsyncClient, registered_domains: set[str]
    ):
        registered_domains.add("example.com")
        resp = await client.get("/health", headers={"Origin": "https://www.example.com"})
        assert resp.headers["access-control-allow-origin"] == "https://www.example.com"
        assert resp.headers["access-control-allow-credentials"] == "true"

    @pytest.mark.asyncio
    async def test_unknown_origin_is_omitted(
        self, client: AsyncClient, registered_domains: set[str]
    ):
        resp = await client.get("/health", headers={"Origin": "https://evil.com"})
        assert "access-control-allow-origin" not in resp.headers

    @pytest.mark.asyncio
    async def test_preflight_for_registered_site(
        self, client: AsyncClient, registered_domains: set[str]
    ):
        registered_domains.add("example.com")
        resp = await client.options(
            "/api/v1/consent/",
            headers={
                "Origin": "https://shop.example.com",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert resp.status_code == 200
        assert resp.headers["access-control-allow-origin"] == "https://shop.example.com"
        assert "POST" in resp.headers["access-control-allow-methods"]
        assert resp.headers["access-control-allow-headers"] == "content-type"

    @pytest.mark.asyncio
    async def test_preflight_for_unknown_origin(
        self, client: AsyncClient, registered_domains: set[str]
    ):
        resp = await client.options(
            "/api/v1/consent/",
            headers={
                "Origin": "https://evil.com",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert resp.status_code == 400
        assert "access-control-allow-origin" not in resp.headers

    @pytest.mark.asyncio
    async def test_same_origin_request_has_no_cors_headers(self, client: AsyncClient):
        resp = await client.get("/health")
        assert "access-control-allow-origin" not in resp.headers
