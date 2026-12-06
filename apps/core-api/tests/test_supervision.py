from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from conftest import ADMIN, bearer, login
from httpx2 import AsyncClient, ConnectError, MockTransport, Request, Response

from app.core.health import get_resources
from app.modules.supervision import monitoring_client


@pytest.fixture
def remote_probes(app_client):
    probes: list[str] = []

    def handle(request: Request) -> Response:
        assert "authorization" not in request.headers
        assert request.url.path == "/health/ready"
        assert request.url.host in {"core-worker", "protocol-gateway"}
        probes.append(request.url.host)
        if request.url.host == "core-worker":
            return Response(
                503,
                json={
                    "service": "core-worker",
                    "status": "down",
                    "checks": {"redis": "down"},
                },
            )
        raise ConnectError("private connection error", request=request)

    async def client() -> AsyncIterator[AsyncClient]:
        async with AsyncClient(transport=MockTransport(handle)) as session:
            yield session

    app_client.app.dependency_overrides[monitoring_client] = client
    app_client.app.dependency_overrides[get_resources] = lambda: SimpleNamespace(
        postgres_available=AsyncMock(return_value=True),
        redis_available=AsyncMock(return_value=True),
    )
    return probes


@pytest.mark.parametrize("path", ["/api/v1/admin/health", "/api/v1/openapi.json"])
def test_technical_information_requires_an_admin(app_client, remote_probes, path):
    anonymous = app_client.get(path)
    assert anonymous.status_code == 401
    assert anonymous.headers["cache-control"] == "no-store"

    response = app_client.get(path, headers=bearer(login(app_client)))
    assert response.status_code == 403
    assert response.headers["cache-control"] == "no-store"
    assert remote_probes == []


def test_admin_supervision_reports_actual_internal_probe_results(app_client, remote_probes):
    response = app_client.get("/api/v1/admin/health", headers=bearer(login(app_client, ADMIN)))

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == [
        {"service": "core-api", "status": "up", "checks": {"postgresql": "up", "redis": "up"}},
        {"service": "core-worker", "status": "down", "checks": {"redis": "down"}},
        {"service": "protocol-gateway", "status": "unreachable", "checks": {}},
    ]
    assert sorted(remote_probes) == ["core-worker", "protocol-gateway"]
    assert "private connection error" not in response.text


def test_admin_can_download_the_openapi_contract(app_client):
    response = app_client.get("/api/v1/openapi.json", headers=bearer(login(app_client, ADMIN)))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    paths = response.json()["paths"]
    assert "/api/v1/admin/health" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/users" in paths
    assert "/api/v1/device-profiles" in paths
    assert app_client.get("/openapi.json").status_code == 404
