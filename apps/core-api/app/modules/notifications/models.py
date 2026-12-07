from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_recipient_read", "recipient_id", "read_at"),
        CheckConstraint("severity IN ('INFO','WARNING','CRITICAL')", name="severity"),
    )

    id: Mapped[UUID] = mapped_column(ForeignKey("action_executions.id"), primary_key=True)
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    rule_name: Mapped[str] = mapped_column(String(100))
    device_name: Mapped[str] = mapped_column(String(100))
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        CheckConstraint("channel IN ('IN_APP','EMAIL')", name="channel"),
        CheckConstraint("status IN ('PENDING','ACCEPTED','RETRY_PENDING','FAILED')", name="status"),
        CheckConstraint("attempts BETWEEN 0 AND 3", name="attempts"),
        Index("ix_notification_deliveries_due", "channel", "status", "next_attempt_at"),
    )

    notification_id: Mapped[UUID] = mapped_column(ForeignKey("notifications.id"), primary_key=True)
    channel: Mapped[str] = mapped_column(String(10), primary_key=True)
    status: Mapped[str] = mapped_column(String(15))
    attempts: Mapped[int]
    requested_email: Mapped[str | None] = mapped_column(String(254))
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(80))
