from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import JsonValue
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.json_storage import json_storage


class DeviceStatus(StrEnum):
    PENDING = "PENDING"
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    DISABLED = "DISABLED"


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'ONLINE', 'OFFLINE', 'DISABLED')", name="status"),
        CheckConstraint("connection_timeout BETWEEN 10 AND 86400", name="connection_timeout"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("device_profiles.id"), index=True)
    protocol_id: Mapped[str] = mapped_column(ForeignKey("protocol_settings.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(2000))
    protocol_config: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)
    status: Mapped[str] = mapped_column(String(10), default=DeviceStatus.PENDING)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connection_timeout: Mapped[int]
    location: Mapped[dict[str, float] | None] = mapped_column(json_storage)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def record_authenticated_activity(self, observed_at: datetime) -> None:
        """Accept a trusted observation from a transport adapter."""
        if self.archived_at is not None or self.status == DeviceStatus.DISABLED:
            return
        last_seen = self.last_seen_at
        if last_seen is not None and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=UTC)
        if last_seen is None or observed_at > last_seen:
            self.last_seen_at = observed_at
            self.offline_at = observed_at + timedelta(seconds=self.connection_timeout)
            self.status = DeviceStatus.ONLINE
