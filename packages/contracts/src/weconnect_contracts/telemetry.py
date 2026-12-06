from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid5

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, StringConstraints

from weconnect_contracts.events import EventEnvelope

MAX_MESSAGE_BYTES = 32768
MeasurementKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]


class ValidatedMeasurements(BaseModel):
    device_id: UUID
    profile_id: UUID
    measured_at: AwareDatetime
    received_at: AwareDatetime
    values: dict[MeasurementKey, JsonValue]


class TelemetryValidated(BaseModel):
    event_id: UUID
    schema_version: Literal[1] = 1
    event_type: Literal["telemetry.validated"] = "telemetry.validated"
    timestamp: AwareDatetime
    correlation_id: UUID
    payload: ValidatedMeasurements


class DeviceConfiguration(BaseModel):
    device_id: UUID
    profile_id: UUID
    protocol_id: str
    protocol_config: dict[str, JsonValue]
    connection_timeout: int


class TelemetryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    message_id: UUID
    measured_at: AwareDatetime
    values: dict[MeasurementKey, JsonValue] = Field(min_length=1, max_length=40)


class IngressMeasurement(TelemetryMessage):
    profile_id: UUID
    protocol_id: str


def telemetry_received(
    body: TelemetryMessage, device: DeviceConfiguration, received_at: datetime | None = None
) -> EventEnvelope:
    event_id = uuid5(device.device_id, str(body.message_id))
    ingress = IngressMeasurement(
        **body.model_dump(), profile_id=device.profile_id, protocol_id=device.protocol_id
    )
    return EventEnvelope(
        event_id=event_id,
        event_type="telemetry.received",
        timestamp=received_at or datetime.now(UTC),
        correlation_id=event_id,
        device_id=device.device_id,
        payload=ingress.model_dump(mode="json"),
    )
