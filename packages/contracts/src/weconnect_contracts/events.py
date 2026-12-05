from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, JsonValue, field_validator


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    event_type: str
    schema_version: Literal[1] = 1
    timestamp: AwareDatetime
    correlation_id: UUID
    device_id: UUID
    payload: dict[str, JsonValue]

    @field_validator("timestamp")
    @classmethod
    def timestamp_in_utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class CommandEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command_id: UUID
    device_id: UUID
    protocol_id: str
    command_key: str
    parameters: dict[str, JsonValue]
    expires_at: AwareDatetime

    @field_validator("expires_at")
    @classmethod
    def expiration_in_utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)
