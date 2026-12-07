from datetime import datetime
from uuid import UUID, uuid4

from pydantic import JsonValue
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.json_storage import json_storage


class Dashboard(Base):
    __tablename__ = "dashboards"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Widget(Base):
    __tablename__ = "widgets"
    __table_args__ = (
        CheckConstraint(
            "x >= 0 AND y >= 0 AND width >= 2 AND height >= 2"
            " AND x + width <= 12 AND y + height <= 72",
            name="grid_bounds",
        ),
    )

    dashboard_id: Mapped[UUID] = mapped_column(
        ForeignKey("dashboards.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(100))
    x: Mapped[int]
    y: Mapped[int]
    width: Mapped[int]
    height: Mapped[int]
    options: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)


class WidgetBinding(Base):
    __tablename__ = "widget_bindings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["dashboard_id", "widget_id"],
            ["widgets.dashboard_id", "widgets.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(kind = 'TELEMETRY' AND telemetry_id IS NOT NULL AND command_id IS NULL)"
            " OR (kind = 'COMMAND' AND command_id IS NOT NULL AND telemetry_id IS NULL)"
            " OR (kind = 'DEVICE_STATUS' AND telemetry_id IS NULL AND command_id IS NULL)",
            name="source_kind",
        ),
    )

    dashboard_id: Mapped[UUID] = mapped_column(primary_key=True)
    widget_id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[UUID] = mapped_column(ForeignKey("devices.id"))
    telemetry_id: Mapped[UUID | None] = mapped_column(ForeignKey("telemetry_definitions.id"))
    command_id: Mapped[UUID | None] = mapped_column(ForeignKey("command_definitions.id"))
    kind: Mapped[str] = mapped_column(String(16))
    parameter_key: Mapped[str | None] = mapped_column(String(64))
    parameters: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)
