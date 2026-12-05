from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from pydantic import JsonValue
from weconnect_contracts.events import CommandEnvelope
from weconnect_protocol_sdk import SDK_API_VERSION, GatewayContext, ProtocolAdapter

from app.registry import ProtocolRegistry, RegistryError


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

    (adapter,) = ProtocolRegistry.discover().adapters()
    assert adapter.protocol_id == "demo"
    assert adapter.configuration_schema() == {"type": "object"}
