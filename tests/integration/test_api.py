"""
tests/integration/test_api.py
Integration tests — requires your PostGIS running on localhost.
Run: pytest tests/integration/ -v
"""

import pytest
from httpx import AsyncClient, ASGITransport
from apps.api.main import app


@pytest.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


class TestHealth:
    @pytest.mark.asyncio
    async def test_root(self, client):
        r = await client.get("/")
        assert r.status_code == 200
        assert r.json()["service"] == "PropAI"

    @pytest.mark.asyncio
    async def test_health_has_db(self, client):
        r = await client.get("/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert "db" in data


class TestKhasraEndpoints:
    @pytest.mark.asyncio
    async def test_schema_validate(self, client):
        r = await client.get("/api/v1/khasra/schema/validate")
        assert r.status_code == 200
        data = r.json()
        assert "table" in data
        assert "row_count" in data
        assert data["row_count"] > 0

    @pytest.mark.asyncio
    async def test_find_at_point_returns_list(self, client):
        # Use Morena district centre
        r = await client.get(
            "/api/v1/khasra/spatial/at-point",
            params={"lat": 26.50, "lon": 77.98}
        )
        assert r.status_code == 200
        assert isinstance(r.json(), list)


class TestSurveyEndpoints:
    @pytest.mark.asyncio
    async def test_progress_returns_districts(self, client):
        r = await client.get("/api/v1/survey/progress/kharif_2024")
        assert r.status_code == 200
        data = r.json()
        assert "districts" in data
        assert isinstance(data["districts"], list)


class TestAdminEndpoints:
    @pytest.mark.asyncio
    async def test_stats(self, client):
        r = await client.get("/api/v1/admin/stats")
        assert r.status_code == 200
        data = r.json()
        assert "total_khasras" in data
        assert data["total_khasras"] is not None and data["total_khasras"] > 0

    @pytest.mark.asyncio
    async def test_db_health(self, client):
        r = await client.get("/api/v1/admin/db/health")
        assert r.status_code == 200
        data = r.json()
        assert "postgis_version" in data
