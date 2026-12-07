from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from operator import eq, ge, gt, le, lt, ne
from uuid import UUID

from pydantic import JsonValue

from app.modules.rules.schemas import ConditionResult, Evaluation, RuleCreate

COMPARATORS = {"EQ": eq, "NE": ne, "GT": gt, "GTE": ge, "LT": lt, "LTE": le}


@dataclass(frozen=True)
class Field:
    key: str
    data_type: str


def evaluate(
    rule: RuleCreate,
    fields: Mapping[UUID, Field],
    values: Mapping[str, JsonValue],
    invalid: set[str],
) -> Evaluation:
    conditions = []
    for condition in rule.conditions:
        field = fields[condition.definition_id]
        actual = values.get(field.key)
        if field.key not in values:
            result = "MISSING"
        elif field.key in invalid:
            result = "INVALID"
        else:
            result = (
                "MATCH" if COMPARATORS[condition.operator](actual, condition.value) else "NO_MATCH"
            )
        conditions.append(
            ConditionResult(
                definition_id=condition.definition_id,
                key=field.key,
                operator=condition.operator,
                expected=condition.value,
                actual=actual,
                result=result,
            )
        )
    trigger = fields[rule.trigger_definition_id].key
    required = {trigger, *(item.key for item in conditions)}
    if trigger not in values:
        return Evaluation(matched=None, reason="TRIGGER_MISSING", conditions=conditions)
    if invalid & required:
        return Evaluation(matched=None, reason="VALUE_INVALID", conditions=conditions)
    if required - values.keys():
        return Evaluation(matched=None, reason="VALUE_MISSING", conditions=conditions)
    combine = all if rule.mode == "AND" else any
    matched = combine(item.result == "MATCH" for item in conditions)
    return Evaluation(
        matched=matched, reason="MATCH" if matched else "NO_MATCH", conditions=conditions
    )


def decision(
    matched: bool | None,
    last_match: bool,
    last_fired_at: datetime | None,
    now: datetime,
    cooldown_seconds: int,
) -> str:
    if matched is None:
        return "INCOMPLETE"
    if not matched:
        return "NO_MATCH"
    if last_match:
        return "ALREADY_MATCHED"
    if last_fired_at is not None and now < last_fired_at + timedelta(seconds=cooldown_seconds):
        return "COOLDOWN"
    return "TRIGGERED"
