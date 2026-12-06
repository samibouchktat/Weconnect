from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.events import EventEnvelope
from weconnect_contracts.telemetry import IngressMeasurement, TelemetryValidated

from app.modules.audit import record_audit
from app.modules.device_profiles.models import TelemetryDefinition
from app.modules.devices.models import Device, DeviceStatus
from app.modules.outbox import enqueue
from app.modules.protocols.models import Protocol
from app.modules.telemetry.models import ProcessedEvent, TelemetryRecord
from app.modules.telemetry.validation import valid_value
from app.modules.users.models import AccountStatus, Role, User


async def store_measurements(
    db: AsyncSession, event: EventEnvelope, ingress: IngressMeasurement
) -> None:
    device = await db.scalar(select(Device).where(Device.id == event.device_id).with_for_update())
    if device is None or await db.get(ProcessedEvent, event.event_id) is not None:
        return
    owner = await db.get(User, device.owner_id)
    protocol = await db.get(Protocol, device.protocol_id)
    now = datetime.now(UTC)
    result = "REJECTED"
    active = (
        owner is not None
        and owner.role == Role.CLIENT
        and owner.status == AccountStatus.ACTIVE
        and protocol is not None
        and protocol.enabled
        and device.status != DeviceStatus.DISABLED
        and device.archived_at is None
        and ingress.profile_id == device.profile_id
        and ingress.protocol_id == device.protocol_id
        and event.timestamp <= now + timedelta(minutes=1)
        and ingress.measured_at <= now + timedelta(minutes=5)
    )
    if active:
        definitions = {
            row.key: row
            for row in await db.scalars(
                select(TelemetryDefinition).where(
                    TelemetryDefinition.profile_id == device.profile_id,
                    TelemetryDefinition.key.in_(ingress.values),
                )
            )
        }
        if definitions.keys() == ingress.values.keys() and all(
            valid_value(value, definitions[key]) for key, value in ingress.values.items()
        ):
            for key, value in ingress.values.items():
                db.add(
                    TelemetryRecord(
                        device_id=device.id,
                        telemetry_definition_id=definitions[key].id,
                        key=key,
                        event_id=event.event_id,
                        value=value,
                        measured_at=ingress.measured_at,
                        received_at=event.timestamp,
                    ),
                )
            device.record_authenticated_activity(event.timestamp)
            enqueue(
                db,
                TelemetryValidated(
                    event_id=event.event_id,
                    timestamp=now,
                    correlation_id=event.correlation_id,
                    payload={
                        "device_id": device.id,
                        "profile_id": device.profile_id,
                        "measured_at": ingress.measured_at,
                        "received_at": event.timestamp,
                        "values": ingress.values,
                    },
                ),
            )
            result = "ACCEPTED"
    if result == "REJECTED":
        record_audit(
            db,
            actor_id=None,
            action="telemetry.rejected",
            subject="device",
            resource_id=device.id,
            result="DENIED",
            correlation_id=event.correlation_id,
        )
    db.add(ProcessedEvent(event_id=event.event_id, result=result, processed_at=now))
