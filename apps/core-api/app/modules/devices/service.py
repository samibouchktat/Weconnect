from datetime import datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import JsonValue
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.device_registry import DEVICE_EVENTS, DeviceChange, DeviceReference

from app.modules.audit import record_audit
from app.modules.auth.sessions import utc
from app.modules.device_profiles.models import CommandDefinition, DeviceProfile, TelemetryDefinition
from app.modules.devices.models import Device, DeviceStatus
from app.modules.outbox import enqueue
from app.modules.protocols.configuration import validate_configuration
from app.modules.protocols.models import Protocol


async def owned_device(
    db: AsyncSession, device_id: UUID, actor_id: UUID, *, lock: bool = False
) -> Device:
    statement = select(Device).where(Device.id == device_id, Device.owner_id == actor_id)
    device = await db.scalar(statement.with_for_update() if lock else statement)
    if device is None:
        raise HTTPException(404, "Équipement introuvable.")
    return device


async def checked_configuration(
    db: AsyncSession,
    owner_id: UUID,
    profile_id: UUID,
    protocol_id: str,
    config: dict[str, JsonValue],
    *,
    existing_profile_id: UUID | None = None,
) -> dict[str, JsonValue]:
    profile = select(DeviceProfile.id).where(
        DeviceProfile.id == profile_id,
        or_(DeviceProfile.visibility == "PUBLIC", DeviceProfile.owner_id == owner_id),
    )
    if profile_id != existing_profile_id:
        profile = profile.where(DeviceProfile.archived_at.is_(None))
    if await db.scalar(profile.with_for_update()) is None:
        raise HTTPException(404, "Version du profil introuvable ou archivée.")

    protocol = await db.scalar(select(Protocol).where(Protocol.id == protocol_id).with_for_update())
    if protocol is None:
        raise HTTPException(404, "Protocole introuvable.")
    if not protocol.enabled:
        raise HTTPException(409, "Ce protocole est désactivé pour les nouvelles configurations.")
    capabilities = await db.execute(
        select(
            exists().where(TelemetryDefinition.profile_id == profile_id),
            exists().where(CommandDefinition.profile_id == profile_id),
        )
    )
    telemetry, commands = capabilities.one()
    if (telemetry and "telemetry" not in protocol.capabilities) or (
        commands and "commands" not in protocol.capabilities
    ):
        raise HTTPException(409, "Les capacités du profil et du protocole sont incompatibles.")
    try:
        return validate_configuration(config, protocol.configuration_schema)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def effective_status(device: Device, now: datetime) -> DeviceStatus:
    if device.status == DeviceStatus.DISABLED:
        return DeviceStatus.DISABLED
    if device.last_seen_at is None:
        return DeviceStatus.PENDING
    if device.offline_at and utc(device.offline_at) <= now:
        return DeviceStatus.OFFLINE
    return DeviceStatus.ONLINE


def record_change(
    db: AsyncSession, device: Device, actor_id: UUID, event_type: DEVICE_EVENTS, now: datetime
) -> None:
    correlation = uuid4()
    enqueue(
        db,
        DeviceChange(
            event_id=uuid4(),
            event_type=event_type,
            correlation_id=correlation,
            timestamp=now,
            payload=DeviceReference(device_id=device.id, protocol_id=device.protocol_id),
        ),
    )
    record_audit(
        db,
        actor_id=actor_id,
        action=event_type,
        subject="device",
        resource_id=device.id,
        correlation_id=correlation,
    )
