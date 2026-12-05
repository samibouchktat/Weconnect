from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Visibility(StrEnum):
    PUBLIC = "PUBLIC"
    PRIVATE = "PRIVATE"


class DataType(StrEnum):
    NUMBER = "NUMBER"
    INTEGER = "INTEGER"
    BOOLEAN = "BOOLEAN"
    STRING = "STRING"
    LOCATION = "LOCATION"


class DeviceProfile(Base):
    __tablename__ = "device_profiles"
    __table_args__ = (
        UniqueConstraint("family_id", "version"),
        CheckConstraint("version >= 1", name="positive_version"),
        CheckConstraint(
            "(visibility = 'PUBLIC' AND owner_id IS NULL)"
            " OR (visibility = 'PRIVATE' AND owner_id IS NOT NULL AND owner_id = created_by)",
            name="visibility_owner",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("device_profiles.id"))
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    visibility: Mapped[str] = mapped_column(String(7))
    version: Mapped[int]
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    telemetry: Mapped[list["TelemetryDefinition"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="TelemetryDefinition.key"
    )
    commands: Mapped[list["CommandDefinition"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="CommandDefinition.key"
    )


class TelemetryDefinition(Base):
    __tablename__ = "telemetry_definitions"
    __table_args__ = (
        UniqueConstraint("profile_id", "key"),
        CheckConstraint(
            "data_type IN ('NUMBER', 'INTEGER', 'BOOLEAN', 'STRING', 'LOCATION')",
            name="data_type",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("device_profiles.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(120))
    data_type: Mapped[str] = mapped_column(String(10))
    unit: Mapped[str | None] = mapped_column(String(30))
    constraints: Mapped[dict[str, Any]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))


class CommandDefinition(Base):
    __tablename__ = "command_definitions"
    __table_args__ = (UniqueConstraint("profile_id", "key"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("device_profiles.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000))
    parameters: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql")
    )
