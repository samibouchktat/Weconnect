from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.health import create_service, get_resources
from app.core.settings import Settings


@pytest.fixture
def resources() -> SimpleNamespace:
    return SimpleNamespace(
        postgres_available=AsyncMock(return_value=True),
        redis_available=AsyncMock(return_value=True),
    )


@pytest.fixture(params=["core-api", "core-worker"])
def client(request: pytest.FixtureRequest, resources: SimpleNamespace):
    settings = Settings(postgres_password="fixture-only", redis_password="fixture-only")
    api = create_service(request.param, settings=settings)
    api.dependency_overrides[get_resources] = lambda: resources
    with TestClient(api) as test_client:
        yield request.param, test_client


def test_liveness_does_not_probe_dependencies(client, resources: SimpleNamespace) -> None:
    service, test_client = client
    response = test_client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"service": service, "status": "up", "checks": {}}
    assert response.headers["cache-control"] == "no-store"
    resources.postgres_available.assert_not_awaited()
    resources.redis_available.assert_not_awaited()


def test_readiness_reports_both_dependencies(client, resources: SimpleNamespace) -> None:
    service, test_client = client
    response = test_client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "service": service,
        "status": "up",
        "checks": {"postgresql": "up", "redis": "up"},
    }
    resources.postgres_available.assert_awaited_once()
    resources.redis_available.assert_awaited_once()


def test_readiness_returns_503_without_exposing_exception(client, resources) -> None:
    _, test_client = client
    resources.redis_available.side_effect = RedisConnectionError("sensitive test detail")
    response = test_client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"postgresql": "up", "redis": "down"}
    assert "sensitive test detail" not in response.text


def test_openapi_describes_readiness_and_503() -> None:
    api = create_service("core-api")
    assert "503" in api.openapi()["paths"]["/health/ready"]["get"]["responses"]
