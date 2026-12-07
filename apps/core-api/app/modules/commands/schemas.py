from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from app.modules.commands.models import State
from app.modules.device_profiles.schemas import Key
from app.modules.users.schemas import InputModel


class CommandCreate(InputModel):
    command_key: Key
    parameters: dict[Key, JsonValue] = Field(default_factory=dict, max_length=20)
    expires_in: Annotated[int, Field(strict=True, ge=10, le=300)] = 60
    request_id: UUID | None = None


class CommandView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_id: UUID
    command_key: str
    command_label: str
    protocol_id: str
    parameters: dict[str, JsonValue]
    status: State
    source: str
    created_at: datetime
    expires_at: datetime
    dispatched_at: datetime | None
    completed_at: datetime | None
