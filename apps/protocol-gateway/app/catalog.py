import asyncio

from fastapi import APIRouter, HTTPException, Request
from weconnect_contracts.device_registry import GatewayCatalog, InstalledProtocol
from weconnect_contracts.service_access import trusted_service
from weconnect_protocol_sdk import ProtocolAdapter

router = APIRouter(prefix="/internal/v1", include_in_schema=False)


async def describe(adapter: ProtocolAdapter, version: str | None) -> InstalledProtocol:
    try:
        async with asyncio.timeout(3):
            available = await adapter.health_check()
    except Exception:
        available = False
    return InstalledProtocol(
        protocol_id=adapter.protocol_id,
        name=adapter.display_name or adapter.protocol_id,
        version=version,
        configuration_schema=adapter.configuration_schema(),
        capabilities=list(adapter.capabilities),
        available=available,
    )


@router.get("/protocols")
async def installed_protocols(request: Request) -> GatewayCatalog:
    if not trusted_service(
        request.headers.get("Authorization"),
        request.app.state.service_token,
    ):
        raise HTTPException(401, "Service interne non authentifié.")
    registry = request.app.state.registry
    return GatewayCatalog(
        protocols=await asyncio.gather(
            *(
                describe(adapter, registry.version(adapter.protocol_id))
                for adapter in registry.adapters()
            )
        )
    )
