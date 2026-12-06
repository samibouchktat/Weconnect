from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue
from weconnect_contracts.events import CommandEnvelope
from weconnect_protocol_sdk import SDK_API_VERSION, GatewayContext, ProtocolAdapter

from app.main import create_app
from app.registry import ProtocolRegistry, RegistryError
from app.settings import Settings


class FixtureAdapter(ProtocolAdapter):
    protocol_id = "demo"
    sdk_api_version = SDK_API_VERSION

    def __init__(self) -> None:
        self.start_called = AsyncMock()
        self.stop_called = AsyncMock()

    def configuration_schema(self) -> dict[str, JsonValue]:
        return {"type": "object"}

    async def start(self, context: GatewayContext) -> None:
        await self.start_called(context)

    async def stop(self) -> None:
        await self.stop_called()

    async def dispatch_command(self, command: CommandEnvelope) -> None:
        raise NotImplementedError

    async def health_check(self) -> bool:
        return True


class IncompatibleAdapter(FixtureAdapter):
    sdk_api_version = -1


def test_registry_rejects_duplicate_protocol_id() -> None:
    with pytest.raises(RegistryError, match="Duplicate protocol ID"):
        ProtocolRegistry([FixtureAdapter(), FixtureAdapter()])


def test_registry_rejects_other_sdk_version() -> None:
    with pytest.raises(RegistryError, match="Incompatible SDK version"):
        ProtocolRegistry([IncompatibleAdapter()])


def test_registry_discovers_an_independent_distribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    metadata = tmp_path / "demo_protocol-1.0.dist-info"
    metadata.mkdir()
    (metadata / "METADATA").write_text("Name: demo-protocol\nVersion: 1.0\n", encoding="utf-8")
    (metadata / "entry_points.txt").write_text(
        "[weconnect.protocols]\ndemo = demo_protocol:Adapter\n", encoding="utf-8"
    )
    (tmp_path / "demo_protocol.py").write_text(
        "from test_registry import FixtureAdapter as Adapter\n", encoding="utf-8"
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    registry = ProtocolRegistry.discover()
    adapter = next(item for item in registry.adapters() if item.protocol_id == "demo")
    assert registry.version("demo") == "1.0"
    assert adapter.protocol_id == "demo"
    assert adapter.configuration_schema() == {"type": "object"}


def test_private_catalog_reports_only_registered_adapter_health() -> None:
    class DegradedAdapter(FixtureAdapter):
        protocol_id = "degraded"

        async def health_check(self) -> bool:
            raise OSError("fixture failure")

    token = "fixture-service-token-with-at-least-32-bytes"
    settings = Settings(redis_password="fixture-only", service_token=token)
    registry = ProtocolRegistry([FixtureAdapter(), DegradedAdapter()])
    with TestClient(create_app(settings, registry)) as client:
        path = "/internal/v1/protocols"
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer other"}).status_code == 401
        response = client.get(path, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert {
            item["protocol_id"]: item["available"] for item in response.json()["protocols"]
        } == {"demo": True, "degraded": False}
