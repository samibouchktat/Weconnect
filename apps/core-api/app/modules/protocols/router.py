from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import StrictBool
from sqlalchemy import select, text
from weconnect_contracts.device_registry import ProtocolReference, ProtocolStatusChange

from app.core.session import DatabaseSession
from app.modules.audit import record_audit
from app.modules.auth.dependencies import AdminUser, CurrentUser
from app.modules.outbox import enqueue
from app.modules.protocols.catalog import GatewayCatalogClient, ProtocolView, protocol_view
from app.modules.protocols.models import Protocol
from app.modules.users.schemas import InputModel

router = APIRouter(tags=["Protocoles"])


class ProtocolStatus(InputModel):
    enabled: StrictBool


async def catalogue(db: DatabaseSession, gateway: GatewayCatalogClient) -> list[ProtocolView]:
    installed = await gateway()
    protocols = await db.scalars(select(Protocol).order_by(Protocol.name, Protocol.id))
    return [protocol_view(protocol, installed) for protocol in protocols]


@router.get("/protocols")
async def list_protocols(
    db: DatabaseSession, gateway: GatewayCatalogClient, _actor: CurrentUser
) -> list[ProtocolView]:
    return await catalogue(db, gateway)


@router.get("/protocols/{protocol_id}")
async def get_protocol(
    protocol_id: str, db: DatabaseSession, gateway: GatewayCatalogClient, _actor: CurrentUser
) -> ProtocolView:
    protocol = await db.get(Protocol, protocol_id)
    if protocol is None:
        raise HTTPException(404, "Protocole introuvable.")
    return protocol_view(protocol, await gateway())


@router.get("/admin/protocols")
async def admin_protocols(
    db: DatabaseSession, gateway: GatewayCatalogClient, _admin: AdminUser
) -> list[ProtocolView]:
    return await catalogue(db, gateway)


@router.post("/admin/protocols/synchronize")
async def synchronize_protocols(
    db: DatabaseSession, gateway: GatewayCatalogClient, admin: AdminUser
) -> list[ProtocolView]:
    installed = await gateway()
    if installed is None:
        raise HTTPException(503, "Catalogue du Gateway injoignable.")
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(912047, 2)"))
    protocols = {
        item.id: item
        for item in await db.scalars(select(Protocol).order_by(Protocol.id).with_for_update())
    }
    for item in installed.values():
        protocol = protocols.get(item.protocol_id)
        if protocol is None:
            protocol = Protocol(id=item.protocol_id, enabled=False)
            db.add(protocol)
        if (
            protocol.name == item.name
            and protocol.version == item.version
            and protocol.configuration_schema == item.configuration_schema
            and protocol.capabilities == item.capabilities
        ):
            continue
        protocol.name = item.name
        protocol.version = item.version
        protocol.configuration_schema = item.configuration_schema
        protocol.capabilities = item.capabilities
        protocol.updated_at = datetime.now(UTC)
        record_audit(
            db,
            actor_id=admin.id,
            action="protocol.catalog.synchronized",
            subject="protocol",
            resource_id=protocol.id,
        )
    await db.commit()
    result = await db.scalars(select(Protocol).order_by(Protocol.name, Protocol.id))
    return [protocol_view(protocol, installed) for protocol in result]


@router.patch("/admin/protocols/{protocol_id}/status")
async def set_protocol_status(
    protocol_id: str,
    body: ProtocolStatus,
    db: DatabaseSession,
    gateway: GatewayCatalogClient,
    admin: AdminUser,
) -> ProtocolView:
    protocol = await db.scalar(select(Protocol).where(Protocol.id == protocol_id).with_for_update())
    if protocol is None:
        raise HTTPException(404, "Protocole introuvable.")
    if protocol.enabled != body.enabled:
        protocol.enabled = body.enabled
        protocol.updated_at = datetime.now(UTC)
        correlation = uuid4()
        enqueue(
            db,
            ProtocolStatusChange(
                event_id=uuid4(),
                correlation_id=correlation,
                timestamp=protocol.updated_at,
                payload=ProtocolReference(protocol_id=protocol_id, enabled=protocol.enabled),
            ),
        )
        record_audit(
            db,
            actor_id=admin.id,
            action="protocol.status.changed",
            subject="protocol",
            resource_id=protocol_id,
            correlation_id=correlation,
        )
        await db.commit()
    return protocol_view(protocol, await gateway())
