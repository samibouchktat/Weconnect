from datetime import datetime
from uuid import UUID, uuid4

from pydantic import JsonValue
from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.json_storage import json_storage


class TelemetryRecord(Base):
    __tablename__ = "telemetry_records"
    __table_args__ = (
        UniqueConstraint("event_id", "telemetry_definition_id"),
        Index("ix_telemetry_records_device_measured", "device_id", "measured_at", "id"),
        Index("ix_telemetry_records_device_key_measured", "device_id", "key", "measured_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    device_id: Mapped[UUID] = mapped_column(ForeignKey("devices.id"))
    telemetry_definition_id: Mapped[UUID] = mapped_column(ForeignKey("telemetry_definitions.id"))
    event_id: Mapped[UUID]
    key: Mapped[str] = mapped_column(String(64))
    value: Mapped[JsonValue] = mapped_column(json_storage, nullable=False)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    result: Mapped[str] = mapped_column(String(16))
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
