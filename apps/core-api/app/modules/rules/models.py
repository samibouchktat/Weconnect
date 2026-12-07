from datetime import datetime
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.json_storage import json_storage


class Rule(Base):
    __tablename__ = "rules"
    __table_args__ = (
        CheckConstraint("mode IN ('AND','OR')", name="mode"),
        CheckConstraint("cooldown_seconds BETWEEN 0 AND 86400", name="cooldown"),
        Index("ix_rules_owner_updated", "owner_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    mode: Mapped[str] = mapped_column(String(3))
    cooldown_seconds: Mapped[int]
    enabled: Mapped[bool]
    revision: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_event_id: Mapped[UUID | None]
    last_match: Mapped[bool]
    last_fired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RuleTrigger(Base):
    __tablename__ = "rule_triggers"
    rule_id: Mapped[UUID] = mapped_column(ForeignKey("rules.id"), primary_key=True)
    device_id: Mapped[UUID] = mapped_column(ForeignKey("devices.id"), index=True)
    definition_id: Mapped[UUID] = mapped_column(ForeignKey("telemetry_definitions.id"))


class RuleCondition(Base):
    __tablename__ = "rule_conditions"
    __table_args__ = (
        CheckConstraint("operator IN ('EQ','NE','GT','GTE','LT','LTE')", name="operator"),
    )
    rule_id: Mapped[UUID] = mapped_column(ForeignKey("rules.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    definition_id: Mapped[UUID] = mapped_column(ForeignKey("telemetry_definitions.id"))
    operator: Mapped[str] = mapped_column(String(3))
    value: Mapped[JsonValue] = mapped_column(json_storage)


class RuleAction(Base):
    __tablename__ = "rule_actions"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'COMMAND' AND device_id IS NOT NULL AND definition_id IS NOT NULL) OR "
            "(kind IN ('IN_APP','EMAIL') AND device_id IS NULL AND definition_id IS NULL)",
            name="configuration",
        ),
    )

    rule_id: Mapped[UUID] = mapped_column(ForeignKey("rules.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    device_id: Mapped[UUID | None] = mapped_column(ForeignKey("devices.id"), index=True)
    definition_id: Mapped[UUID | None] = mapped_column(ForeignKey("command_definitions.id"))
    config: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)


class RuleExecution(Base):
    __tablename__ = "rule_executions"
    __table_args__ = (
        UniqueConstraint("rule_id", "event_id"),
        Index("ix_rule_executions_history", "rule_id", "executed_at"),
        CheckConstraint("outcome IN ('TRIGGERED','COOLDOWN')", name="outcome"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    rule_id: Mapped[UUID] = mapped_column(ForeignKey("rules.id"))
    event_id: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(String(12))
    configuration: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)
    evaluation: Mapped[dict[str, JsonValue]] = mapped_column(json_storage)


class ActionExecution(Base):
    __tablename__ = "action_executions"
    __table_args__ = (UniqueConstraint("execution_id", "position"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    execution_id: Mapped[UUID] = mapped_column(ForeignKey("rule_executions.id"))
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(12))
    detail: Mapped[str | None] = mapped_column(String(255))
    command_id: Mapped[UUID | None] = mapped_column(ForeignKey("commands.id"))
