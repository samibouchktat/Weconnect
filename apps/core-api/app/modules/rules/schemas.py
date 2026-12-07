from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue, StringConstraints, model_validator
from weconnect_contracts.telemetry import MeasurementKey

from app.modules.users.schemas import InputModel, Name

Operator = Literal["EQ", "NE", "GT", "GTE", "LT", "LTE"]
Mode = Literal["AND", "OR"]
Severity = Literal["INFO", "WARNING", "CRITICAL"]


class Condition(InputModel):
    definition_id: UUID
    operator: Operator
    value: JsonValue


class CommandAction(InputModel):
    kind: Literal["COMMAND"]
    device_id: UUID
    definition_id: UUID
    parameters: dict[str, JsonValue] = Field(default_factory=dict, max_length=20)


class NotificationAction(InputModel):
    kind: Literal["IN_APP", "EMAIL"]
    severity: Severity = "INFO"
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]

    @model_validator(mode="after")
    def validate_content(self) -> "NotificationAction":
        if any(character in self.title for character in "\r\n\x00") or "\x00" in self.message:
            raise ValueError("Le titre doit tenir sur une ligne.")
        return self


Action = Annotated[CommandAction | NotificationAction, Field(discriminator="kind")]


class RuleCreate(InputModel):
    name: Name
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    device_id: UUID
    trigger_definition_id: UUID
    mode: Mode = "AND"
    conditions: list[Condition] = Field(min_length=1, max_length=12)
    actions: list[Action] = Field(min_length=1, max_length=8)
    cooldown_seconds: int = Field(default=60, strict=True, ge=0, le=86400)


class RulePatch(InputModel):
    revision: int = Field(strict=True, ge=1)
    enabled: bool | None = Field(default=None, strict=True)
    configuration: RuleCreate | None = None

    @model_validator(mode="after")
    def changes(self) -> "RulePatch":
        if self.enabled is None and self.configuration is None:
            raise ValueError("Indiquez une modification.")
        return self


class RuleView(RuleCreate):
    id: UUID
    enabled: bool
    revision: int


class RuleSummary(BaseModel):
    id: UUID
    name: str
    enabled: bool
    revision: int
    updated_at: datetime


class DryRun(InputModel):
    values: dict[MeasurementKey, JsonValue] = Field(max_length=40)


class ConditionResult(BaseModel):
    definition_id: UUID
    key: str
    operator: Operator
    expected: JsonValue
    actual: JsonValue = None
    result: Literal["MATCH", "NO_MATCH", "MISSING", "INVALID"]


class Evaluation(BaseModel):
    matched: bool | None
    reason: Literal["MATCH", "NO_MATCH", "TRIGGER_MISSING", "VALUE_MISSING", "VALUE_INVALID"]
    conditions: list[ConditionResult]


class Simulation(Evaluation):
    decision: str
    actions: list[Action]


class ActionResult(BaseModel):
    kind: str
    status: str
    detail: str | None = None
    resource_id: UUID | None = None


class ExecutionView(BaseModel):
    id: UUID
    event_id: UUID
    executed_at: datetime
    outcome: str
    actions: list[ActionResult]
    configuration: RuleCreate
    evaluation: Evaluation
