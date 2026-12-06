import asyncio
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from httpx2 import AsyncClient, RequestError
from pydantic import BaseModel, JsonValue
from weconnect_contracts.device_registry import GatewayCatalog, InstalledProtocol

from app.modules.protocols.configuration import property_rules
from app.modules.protocols.models import Protocol


class ProtocolView(BaseModel):
    id: str
    name: str
    version: str | None
    configuration_schema: dict[str, JsonValue]
    capabilities: list[str]
    enabled: bool
    installed: bool | None
    available: bool
    configuration_supported: bool


def protocol_view(
    protocol: Protocol, installed: dict[str, InstalledProtocol] | None
) -> ProtocolView:
    entry = installed.get(protocol.id) if installed is not None else None
    current = (
        entry is not None
        and (protocol.version is None or entry.version == protocol.version)
        and entry.configuration_schema == protocol.configuration_schema
        and entry.capabilities == protocol.capabilities
    )
    try:
        property_rules(protocol.configuration_schema)
        supported = True
    except ValueError:
        supported = False
    return ProtocolView(
        id=protocol.id,
        name=protocol.name,
        version=protocol.version,
        configuration_schema=protocol.configuration_schema,
        capabilities=protocol.capabilities,
        enabled=protocol.enabled,
        installed=entry is not None if installed is not None else None,
        available=bool(entry and entry.available and current and supported),
        configuration_supported=supported,
    )


def gateway_catalog_client(
    request: Request,
) -> Callable[[], Coroutine[Any, Any, dict[str, InstalledProtocol] | None]]:
    async def fetch() -> dict[str, InstalledProtocol] | None:
        token = request.app.state.service_token
        if token is None:
            return None
        try:
            async with (
                asyncio.timeout(4),
                AsyncClient(timeout=4, trust_env=False, follow_redirects=False) as client,
            ):
                response = await client.get(
                    "http://protocol-gateway:8000/internal/v1/protocols",
                    headers={"Authorization": f"Bearer {token.get_secret_value()}"},
                )
            if response.status_code != 200:
                return None
            result = GatewayCatalog.model_validate_json(response.content)
            return {item.protocol_id: item for item in result.protocols}
        except (TimeoutError, RequestError, ValueError):
            return None

    return fetch


GatewayCatalogClient = Annotated[
    Callable[[], Coroutine[Any, Any, dict[str, InstalledProtocol] | None]],
    Depends(gateway_catalog_client),
]
