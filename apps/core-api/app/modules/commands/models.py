from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.json_storage import json_storage


class State(StrEnum):
    PENDING = "PENDING"
    DISPATCHED = "DISPATCHED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


ACTIVE_STATES = (State.PENDING, State.DISPATCHED)
TERMINAL_STATES = (State.SUCCEEDED, State.FAILED, State.EXPIRED)


class Command(Base):
    __tablename__ = "commands"
    __table_args__ = (
        UniqueConstraint("device_id", "request_id"),
        CheckConstraint(
            "status IN ('PENDING','DISPATCHED','SUCCEEDED','FAILED','EXPIRED')", name="status"
        ),
        CheckConstraint("source IN ('MANUAL','AUTOMATION')", name="source"),
        Index("ix_commands_device_created", "device_id", "created_at", "id"),
        Index("ix_commands_status_expiry", "status", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    device_id: Mapped[UUID] = mapped_column(ForeignKey("devices.id"))
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("device_profiles.id"))
    protocol_id: Mapped[str] = mapped_column(ForeignKey("protocol_settings.id"))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    request_id: Mapped[UUID | None]
    command_key: Mapped[str] = mapped_column(String(64))
    command_label: Mapped[str] = mapped_column(String(120))
    parameters: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)
    status: Mapped[str] = mapped_column(String(12))
    source: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
