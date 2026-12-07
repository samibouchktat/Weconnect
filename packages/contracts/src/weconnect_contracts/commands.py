from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid5

from pydantic import AwareDatetime, BaseModel, ConfigDict, StrictBool

from weconnect_contracts.events import CommandEnvelope, EventEnvelope

CommandState = Literal["PENDING", "DISPATCHED", "SUCCEEDED", "FAILED", "EXPIRED"]


class CommandRequested(BaseModel):
    event_id: UUID
    event_type: Literal["command.requested"] = "command.requested"
    schema_version: Literal[1] = 1
    timestamp: AwareDatetime
    correlation_id: UUID
    payload: CommandEnvelope


class CommandUpdate(BaseModel):
    command_id: UUID
    device_id: UUID
    status: CommandState
    completed_at: AwareDatetime | None


class CommandUpdated(BaseModel):
    event_id: UUID
    event_type: Literal["command.updated"] = "command.updated"
    schema_version: Literal[1] = 1
    timestamp: AwareDatetime
    correlation_id: UUID
    payload: CommandUpdate


class DeviceAck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: StrictBool


class MqttAck(DeviceAck):
    command_id: UUID


class CommandDeliveryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command_id: UUID
    success: StrictBool | None = None


def transport_event(
    device_id: UUID, command_id: UUID, *, success: bool | None = None
) -> EventEnvelope:
    event_type = "command.dispatched" if success is None else "command.acknowledged"
    return EventEnvelope(
        event_id=uuid5(command_id, f"{device_id}:{event_type}:{success}"),
        event_type=event_type,
        timestamp=datetime.now(UTC),
        correlation_id=command_id,
        device_id=device_id,
        payload=CommandDeliveryResult(command_id=command_id, success=success).model_dump(
            mode="json"
        ),
    )
