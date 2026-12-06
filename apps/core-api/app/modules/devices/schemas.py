from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    StringConstraints,
    model_validator,
)

from app.modules.devices.models import DeviceStatus
from app.modules.users.schemas import InputModel

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ProtocolId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
ConnectionTimeout = Annotated[int, Field(strict=True, ge=10, le=86400)]


class Location(InputModel):
    lat: float = Field(strict=True, ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(strict=True, ge=-180, le=180, allow_inf_nan=False)


class DeviceCreate(InputModel):
    name: Name
    description: Description = ""
    profile_id: UUID
    protocol_id: ProtocolId
    protocol_config: dict[str, JsonValue] = Field(default_factory=dict, max_length=40)
    connection_timeout: ConnectionTimeout = 60
    location: Location | None = None


class DevicePatch(InputModel):
    name: Name | None = None
    description: Description | None = None
    profile_id: UUID | None = None
    protocol_id: ProtocolId | None = None
    protocol_config: dict[str, JsonValue] | None = Field(default=None, max_length=40)
    connection_timeout: ConnectionTimeout | None = None
    enabled: StrictBool | None = None
    location: Location | None = None

    @model_validator(mode="after")
    def reject_null_fields(self) -> "DevicePatch":
        if any(getattr(self, key) is None for key in self.model_fields_set - {"location"}):
            raise ValueError("Les champs modifiés ne peuvent pas être nuls.")
        return self


class InventoryDevice(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner_id: UUID
    profile_id: UUID
    protocol_id: str
    name: str
    status: DeviceStatus
    last_seen_at: datetime | None
    connection_timeout: int
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class DeviceView(InventoryDevice):
    description: str
    protocol_config: dict[str, JsonValue]
    location: Location | None


class CredentialIssued(BaseModel):
    identifier: str
    secret: str
    kind: str
    expires_at: datetime | None
    usable: bool = False


class DeviceRegistered(BaseModel):
    device: DeviceView
    credential: CredentialIssued


class DevicePage(BaseModel):
    items: list[DeviceView]
    total: int
    statuses: dict[DeviceStatus, int]


class InventoryPage(BaseModel):
    items: list[InventoryDevice]
    total: int
    statuses: dict[DeviceStatus, int]
