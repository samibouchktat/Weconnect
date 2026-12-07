from datetime import UTC, datetime
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import DateTime, Index, String
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column
from weconnect_contracts.commands import CommandRequested, CommandUpdated
from weconnect_contracts.device_registry import DeviceChange, ProtocolStatusChange
from weconnect_contracts.notifications import (
    NotificationCreated,
    NotificationFinished,
    NotificationRequested,
)
from weconnect_contracts.telemetry import TelemetryValidated

from app.core.database import Base
from app.core.json_storage import json_storage


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (Index("ix_outbox_events_due", "published_at", "next_attempt_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64))
    schema_version: Mapped[int]
    payload: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)
    correlation_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)


def enqueue(
    db: AsyncSession,
    event: DeviceChange
    | ProtocolStatusChange
    | TelemetryValidated
    | CommandRequested
    | CommandUpdated
    | NotificationCreated
    | NotificationRequested
    | NotificationFinished,
) -> None:
    db.add(
        OutboxEvent(
            id=event.event_id,
            event_type=event.event_type,
            schema_version=event.schema_version,
            payload=event.payload.model_dump(mode="json"),
            correlation_id=event.correlation_id,
            created_at=event.timestamp,
            next_attempt_at=datetime.now(UTC),
        )
    )
