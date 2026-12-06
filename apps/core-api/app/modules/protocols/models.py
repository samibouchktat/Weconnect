from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.json_storage import json_storage


class Protocol(Base):
    __tablename__ = "protocol_settings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[str | None] = mapped_column(String(64))
    configuration_schema: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)
    capabilities: Mapped[list[str]] = mapped_column(json_storage)
    enabled: Mapped[bool]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
