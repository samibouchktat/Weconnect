from datetime import UTC, datetime
from uuid import uuid4, uuid5

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.telemetry import TelemetryValidated

from app.modules.audit import record_audit
from app.modules.auth.sessions import lock_user, utc
from app.modules.commands.schemas import CommandCreate
from app.modules.commands.service import create as create_command
from app.modules.devices.models import Device, DeviceStatus
from app.modules.notifications.service import request_notification
from app.modules.protocols.models import Protocol
from app.modules.rules.domain import decision
from app.modules.rules.models import ActionExecution, Rule, RuleExecution, RuleTrigger
from app.modules.rules.schemas import CommandAction, RuleCreate
from app.modules.rules.service import assess, command_target, configuration, definitions
from app.modules.users.models import AccountStatus, Role, User


async def dispatch(
    db: AsyncSession,
    execution: RuleExecution,
    draft: RuleCreate,
    owner: User,
    source: Device,
    now: datetime,
    event: TelemetryValidated,
) -> None:
    for position, action in enumerate(draft.actions):
        outcome = ActionExecution(
            id=uuid5(execution.id, str(position)),
            execution_id=execution.id,
            position=position,
            kind=action.kind,
            status="PENDING",
        )
        db.add(outcome)
        await db.flush()
        if isinstance(action, CommandAction):
            try:
                async with db.begin_nested():
                    target, definition = await command_target(db, action, owner.id, lock=True)
                    command = await create_command(
                        db,
                        target,
                        owner,
                        CommandCreate(
                            command_key=definition.key,
                            parameters=action.parameters,
                            request_id=outcome.id,
                        ),
                        source="AUTOMATION",
                    )
                    await db.flush()
                    outcome.command_id = command.id
            except HTTPException as error:
                outcome.status = "FAILED"
                outcome.detail = str(error.detail)[:255]
        else:
            outcome.status = await request_notification(
                db, action, outcome.id, owner, draft.name, source.name, now, event.correlation_id
            )
            if outcome.status == "FAILED":
                outcome.detail = "Adresse e-mail non vérifiée."


async def process_event(db: AsyncSession, event: TelemetryValidated) -> None:
    data = event.payload
    enabled_rule = (
        select(Rule.id)
        .join(RuleTrigger)
        .where(
            RuleTrigger.device_id == Device.id,
            Rule.owner_id == Device.owner_id,
            Rule.enabled.is_(True),
            Rule.archived_at.is_(None),
            Rule.starts_at <= data.received_at,
        )
        .exists()
    )
    owner_id = await db.scalar(
        select(Device.owner_id).where(Device.id == data.device_id, enabled_rule)
    )
    if owner_id is None:
        return
    owner = await lock_user(db, owner_id)
    if owner is None or owner.role != Role.CLIENT or owner.status != AccountStatus.ACTIVE:
        return
    source = await db.get(Device, data.device_id)
    if (
        source is None
        or source.archived_at is not None
        or source.status == DeviceStatus.DISABLED
        or source.profile_id != data.profile_id
    ):
        return
    protocol = await db.get(Protocol, source.protocol_id)
    if protocol is None or not protocol.enabled:
        return
    rules = (
        await db.scalars(
            select(Rule)
            .join(RuleTrigger)
            .where(
                RuleTrigger.device_id == source.id,
                Rule.owner_id == owner.id,
                Rule.enabled.is_(True),
                Rule.archived_at.is_(None),
                Rule.starts_at <= data.received_at,
            )
            .order_by(Rule.id)
            .with_for_update(of=Rule)
        )
    ).all()
    if not rules:
        return
    fields = await definitions(db, source.profile_id)
    now = datetime.now(UTC)
    for rule in rules:
        if rule.last_received_at is not None and (data.received_at, event.event_id) <= (
            utc(rule.last_received_at),
            rule.last_event_id,
        ):
            continue
        draft = await configuration(db, rule)
        evaluation = assess(draft, fields, data.values)
        if evaluation is None or evaluation.matched is None:
            continue
        outcome = decision(
            evaluation.matched,
            rule.last_match,
            utc(rule.last_fired_at) if rule.last_fired_at else None,
            now,
            rule.cooldown_seconds,
        )
        rule.last_received_at = data.received_at
        rule.last_event_id = event.event_id
        rule.last_match = evaluation.matched
        if outcome not in {"TRIGGERED", "COOLDOWN"}:
            continue
        existing = await db.scalar(
            select(RuleExecution.id).where(
                RuleExecution.rule_id == rule.id, RuleExecution.event_id == event.event_id
            )
        )
        if existing is not None:
            continue
        execution = RuleExecution(
            id=uuid4(),
            rule_id=rule.id,
            event_id=event.event_id,
            executed_at=now,
            outcome=outcome,
            configuration=draft.model_dump(mode="json"),
            evaluation=evaluation.model_dump(mode="json"),
        )
        db.add(execution)
        await db.flush()
        if outcome == "TRIGGERED":
            rule.last_fired_at = now
            await dispatch(db, execution, draft, owner, source, now, event)
        record_audit(
            db,
            actor_id=None,
            action=f"rule.{outcome.lower()}",
            subject="rule",
            resource_id=rule.id,
            correlation_id=event.correlation_id,
        )
