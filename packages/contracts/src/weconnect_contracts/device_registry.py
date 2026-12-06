from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

DEVICE_EVENTS = Literal[
    "device.created", "device.config.updated", "device.archived", "device.credentials.rotated"
]


class DeviceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: UUID
    protocol_id: str


class ProtocolReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_id: str
    enabled: bool


class ChangeEnvelope(BaseModel):
    event_id: UUID
    correlation_id: UUID
    timestamp: datetime
    schema_version: Literal[1] = 1


class DeviceChange(ChangeEnvelope):
    event_type: DEVICE_EVENTS
    payload: DeviceReference


class ProtocolStatusChange(ChangeEnvelope):
    event_type: Literal["protocol.status.changed"] = "protocol.status.changed"
    payload: ProtocolReference


class InstalledProtocol(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=120)
    version: str | None = Field(default=None, max_length=64)
    configuration_schema: dict[str, JsonValue]
    capabilities: list[str] = Field(max_length=32)
    available: bool


class GatewayCatalog(BaseModel):
    schema_version: Literal[1] = 1
    protocols: list[InstalledProtocol] = Field(max_length=100)
