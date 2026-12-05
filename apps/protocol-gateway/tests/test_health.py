from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from test_registry import FixtureAdapter

from app.main import create_app
from app.registry import ProtocolRegistry
from app.settings import Settings


@pytest.fixture
def redis(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    client = AsyncMock()
    client.ping.return_value = True
    monkeypatch.setattr("app.main.Redis", lambda **_: client)
    return client


def test_gateway_reports_actual_redis_probe_and_adapter_status(redis: AsyncMock) -> None:
    adapter = FixtureAdapter()
    settings = Settings(redis_password="fixture-only")
    with TestClient(create_app(settings, ProtocolRegistry([adapter]))) as client:
        assert client.get("/health/live").status_code == 200
        redis.ping.assert_not_awaited()
        assert client.get("/health/ready").json() == {
            "service": "protocol-gateway",
            "status": "up",
            "checks": {"redis": "up", "adapter:demo": "up"},
        }
        adapter.start_called.assert_awaited_once()
    adapter.stop_called.assert_awaited_once()
    redis.aclose.assert_awaited_once()


def test_gateway_returns_503_when_redis_is_down(redis: AsyncMock) -> None:
    redis.ping.side_effect = OSError("sensitive test detail")
    settings = Settings(redis_password="fixture-only")
    with TestClient(create_app(settings, ProtocolRegistry())) as client:
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json()["checks"] == {"redis": "down"}
        assert "sensitive test detail" not in response.text


def test_gateway_releases_resources_after_failed_adapter_start(redis: AsyncMock) -> None:
    adapter = FixtureAdapter()
    adapter.start_called.side_effect = RuntimeError("fixture startup error")
    settings = Settings(redis_password="fixture-only")
    with (
        pytest.raises(RuntimeError, match="fixture startup error"),
        TestClient(create_app(settings, ProtocolRegistry([adapter]))),
    ):
        pytest.fail("Gateway started with a failed adapter")
    adapter.stop_called.assert_awaited_once()
    redis.aclose.assert_awaited_once()
