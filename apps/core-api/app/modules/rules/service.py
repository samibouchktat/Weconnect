from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from pydantic import JsonValue, TypeAdapter
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.commands.service import validate_parameters
from app.modules.device_profiles.models import CommandDefinition, TelemetryDefinition
from app.modules.devices.models import Device, DeviceStatus
from app.modules.protocols.models import Protocol
from app.modules.rules.domain import Field, evaluate
from app.modules.rules.models import Rule, RuleAction, RuleCondition, RuleTrigger
from app.modules.rules.schemas import (
    Action,
    CommandAction,
    Condition,
    Evaluation,
    RuleCreate,
    RuleView,
)
from app.modules.telemetry.validation import valid_value

action_type = TypeAdapter(Action)


async def owned_rule(db: AsyncSession, rule_id: UUID, owner_id: UUID, *, write=False) -> Rule:
    rule = await db.scalar(
        select(Rule)
        .where(Rule.id == rule_id, Rule.owner_id == owner_id, Rule.archived_at.is_(None))
        .with_for_update(read=not write)
    )
    if rule is None:
        raise HTTPException(404, "Règle introuvable.")
    return rule


async def device_for_owner(
    db: AsyncSession, device_id: UUID, owner_id: UUID, *, lock=False
) -> Device:
    query = select(Device).where(Device.id == device_id, Device.owner_id == owner_id)
    device = await db.scalar(query.with_for_update() if lock else query)
    if device is None:
        raise HTTPException(404, "Équipement de la règle introuvable.")
    if device.archived_at is not None or device.status == DeviceStatus.DISABLED:
        raise HTTPException(409, "Un équipement de la règle est désactivé ou archivé.")
    return device


async def command_target(
    db: AsyncSession, action: CommandAction, owner: UUID, *, lock=False
) -> tuple[Device, CommandDefinition]:
    device = await device_for_owner(db, action.device_id, owner, lock=lock)
    definition = await db.get(CommandDefinition, action.definition_id)
    if definition is None or definition.profile_id != device.profile_id:
        raise HTTPException(422, "La commande ne correspond pas au profil de la cible.")
    return device, definition


async def definitions(db: AsyncSession, profile_id: UUID) -> dict[UUID, TelemetryDefinition]:
    return {
        item.id: item
        for item in await db.scalars(
            select(TelemetryDefinition).where(TelemetryDefinition.profile_id == profile_id)
        )
    }


async def validate_configuration(db: AsyncSession, draft: RuleCreate, owner_id: UUID) -> None:
    device = await device_for_owner(db, draft.device_id, owner_id)
    fields = await definitions(db, device.profile_id)
    if draft.trigger_definition_id not in fields:
        raise HTTPException(422, "Le déclencheur doit appartenir au profil de la source.")
    for condition in draft.conditions:
        field = fields.get(condition.definition_id)
        if field is None:
            raise HTTPException(
                422, "Toutes les conditions doivent utiliser le profil de la source."
            )
        if condition.operator not in ("EQ", "NE") and field.data_type not in ("NUMBER", "INTEGER"):
            raise HTTPException(422, "Les comparaisons d’ordre exigent une mesure numérique.")
        if not valid_value(condition.value, field):
            raise HTTPException(422, f"Le seuil de « {field.label} » ne respecte pas son profil.")
    for action in draft.actions:
        if isinstance(action, CommandAction):
            target, definition = await command_target(db, action, owner_id)
            protocol = await db.get(Protocol, target.protocol_id)
            if protocol is None or not protocol.enabled or "commands" not in protocol.capabilities:
                raise HTTPException(409, "Le protocole de la cible ne permet pas les commandes.")
            validate_parameters(definition, action.parameters)


async def configuration(db: AsyncSession, rule: Rule) -> RuleCreate:
    trigger = await db.get(RuleTrigger, rule.id)
    conditions = await db.scalars(
        select(RuleCondition)
        .where(RuleCondition.rule_id == rule.id)
        .order_by(RuleCondition.position)
    )
    actions = await db.scalars(
        select(RuleAction).where(RuleAction.rule_id == rule.id).order_by(RuleAction.position)
    )
    return RuleCreate(
        name=rule.name,
        description=rule.description,
        device_id=trigger.device_id,
        trigger_definition_id=trigger.definition_id,
        mode=rule.mode,
        cooldown_seconds=rule.cooldown_seconds,
        conditions=[
            Condition(definition_id=row.definition_id, operator=row.operator, value=row.value)
            for row in conditions
        ],
        actions=[
            action_type.validate_python(
                {
                    "kind": row.kind,
                    **row.config,
                    **(
                        {"device_id": row.device_id, "definition_id": row.definition_id}
                        if row.kind == "COMMAND"
                        else {}
                    ),
                }
            )
            for row in actions
        ],
    )


async def view(db: AsyncSession, rule: Rule) -> RuleView:
    draft = await configuration(db, rule)
    return RuleView(**draft.model_dump(), id=rule.id, enabled=rule.enabled, revision=rule.revision)


async def save_configuration(db: AsyncSession, rule: Rule, draft: RuleCreate) -> None:
    rule.name = draft.name
    rule.description = draft.description
    rule.mode = draft.mode
    rule.cooldown_seconds = draft.cooldown_seconds
    trigger = await db.get(RuleTrigger, rule.id)
    if trigger is None:
        trigger = RuleTrigger(rule_id=rule.id)
        db.add(trigger)
    trigger.device_id = draft.device_id
    trigger.definition_id = draft.trigger_definition_id
    await db.execute(delete(RuleCondition).where(RuleCondition.rule_id == rule.id))
    await db.execute(delete(RuleAction).where(RuleAction.rule_id == rule.id))
    for position, condition in enumerate(draft.conditions):
        db.add(RuleCondition(rule_id=rule.id, position=position, **condition.model_dump()))
    for position, action in enumerate(draft.actions):
        db.add(
            RuleAction(
                rule_id=rule.id,
                position=position,
                kind=action.kind,
                device_id=action.device_id if isinstance(action, CommandAction) else None,
                definition_id=action.definition_id if isinstance(action, CommandAction) else None,
                config=action.model_dump(
                    mode="json", exclude={"kind", "device_id", "definition_id"}
                ),
            )
        )
    await db.flush()


def assess(
    draft: RuleCreate, fields: dict[UUID, TelemetryDefinition], values: dict[str, JsonValue]
) -> Evaluation | None:
    required = {draft.trigger_definition_id, *(row.definition_id for row in draft.conditions)}
    if required - fields.keys():
        return None
    by_key = {field.key: field for field in fields.values()}
    invalid = {
        key
        for key, value in values.items()
        if key not in by_key or not valid_value(value, by_key[key])
    }
    return evaluate(
        draft,
        {field_id: Field(field.key, field.data_type) for field_id, field in fields.items()},
        values,
        invalid,
    )


async def pause_owner(db: AsyncSession, owner_id: UUID) -> None:
    await db.execute(
        update(Rule)
        .where(Rule.owner_id == owner_id, Rule.enabled.is_(True))
        .values(
            enabled=False, starts_at=None, updated_at=datetime.now(UTC), revision=Rule.revision + 1
        )
    )


async def disable_referencing(db: AsyncSession, device_id: UUID, owner_id: UUID) -> None:
    now = datetime.now(UTC)
    await db.execute(
        update(Rule)
        .where(
            Rule.owner_id == owner_id,
            Rule.enabled.is_(True),
            Rule.archived_at.is_(None),
            Rule.id.in_(
                select(RuleTrigger.rule_id)
                .where(RuleTrigger.device_id == device_id)
                .union(select(RuleAction.rule_id).where(RuleAction.device_id == device_id))
            ),
        )
        .values(enabled=False, starts_at=None, updated_at=now, revision=Rule.revision + 1)
    )
