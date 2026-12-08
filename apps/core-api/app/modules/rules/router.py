from collections import defaultdict
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.core.session import DatabaseSession
from app.modules.audit import record_audit
from app.modules.auth.dependencies import AdminUser, unauthorized
from app.modules.auth.sessions import lock_user, utc
from app.modules.commands.models import Command
from app.modules.devices.router import ClientUser
from app.modules.notifications.models import NotificationDelivery
from app.modules.rules.domain import decision
from app.modules.rules.models import ActionExecution, Rule, RuleExecution
from app.modules.rules.schemas import (
    ActionResult,
    DryRun,
    ExecutionView,
    RuleCreate,
    RulePatch,
    RuleSummary,
    RuleView,
    Simulation,
)
from app.modules.rules.service import (
    assess,
    configuration,
    definitions,
    device_for_owner,
    owned_rule,
    save_configuration,
    validate_configuration,
    view,
)
from app.modules.users.models import AccountStatus

router = APIRouter(tags=["Automation Studio"])


async def ensure_active_owner(db: DatabaseSession, owner: ClientUser) -> None:
    current = await lock_user(db, owner.id)
    if current is None or current.status != AccountStatus.ACTIVE:
        raise unauthorized()


@router.get("/admin/rules")
async def inventory(db: DatabaseSession, _admin: AdminUser) -> dict[str, int]:
    count, active = (
        await db.execute(
            select(func.count(Rule.id), func.count(Rule.id).filter(Rule.enabled.is_(True))).where(
                Rule.archived_at.is_(None)
            )
        )
    ).one()
    return {"rules": count, "enabled": active}


@router.get("/rules")
async def list_rules(
    db: DatabaseSession,
    owner: ClientUser,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[RuleSummary]:
    rows = await db.scalars(
        select(Rule)
        .where(Rule.owner_id == owner.id, Rule.archived_at.is_(None))
        .order_by(Rule.updated_at.desc(), Rule.id)
        .offset(offset)
        .limit(limit)
    )
    return [
        RuleSummary(
            id=row.id,
            name=row.name,
            enabled=row.enabled,
            revision=row.revision,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@router.post("/rules", status_code=201)
async def create(body: RuleCreate, db: DatabaseSession, owner: ClientUser) -> RuleView:
    await ensure_active_owner(db, owner)
    await validate_configuration(db, body, owner.id)
    rule = Rule(
        id=uuid4(),
        owner_id=owner.id,
        updated_at=datetime.now(UTC),
        enabled=False,
        revision=1,
        last_match=False,
        name=body.name,
        description=body.description,
        mode=body.mode,
        cooldown_seconds=body.cooldown_seconds,
    )
    db.add(rule)
    await db.flush()
    await save_configuration(db, rule, body)
    record_audit(db, actor_id=owner.id, action="rule.created", subject="rule", resource_id=rule.id)
    await db.commit()
    return RuleView(**body.model_dump(), id=rule.id, enabled=False, revision=rule.revision)


@router.get("/rules/{rule_id}")
async def detail(rule_id: UUID, db: DatabaseSession, owner: ClientUser) -> RuleView:
    return await view(db, await owned_rule(db, rule_id, owner.id))


@router.patch("/rules/{rule_id}")
async def revise(
    rule_id: UUID,
    body: RulePatch,
    db: DatabaseSession,
    owner: ClientUser,
) -> RuleView:
    await ensure_active_owner(db, owner)
    rule = await owned_rule(db, rule_id, owner.id, write=True)
    if rule.revision != body.revision:
        raise HTTPException(409, "La règle a changé. Rechargez-la avant de modifier.")
    previous = await configuration(db, rule)
    draft = body.configuration or previous
    metadata = {"name", "description"}
    logic_changed = draft.model_dump(exclude=metadata) != previous.model_dump(exclude=metadata)
    now = datetime.now(UTC)
    if body.configuration is not None or body.enabled is True:
        await validate_configuration(db, draft, owner.id)
    if body.configuration:
        await save_configuration(db, rule, draft)
    enabled = rule.enabled if body.enabled is None else body.enabled
    if enabled != rule.enabled or logic_changed:
        rule.enabled = enabled
        rule.starts_at = now if enabled else None
        rule.last_match = False
        rule.last_received_at = rule.last_event_id = None
    rule.updated_at = now
    rule.revision += 1
    record_audit(db, actor_id=owner.id, action="rule.updated", subject="rule", resource_id=rule.id)
    await db.commit()
    return RuleView(**draft.model_dump(), id=rule.id, enabled=rule.enabled, revision=rule.revision)


@router.delete("/rules/{rule_id}", status_code=204)
async def archive(rule_id: UUID, db: DatabaseSession, owner: ClientUser) -> None:
    await ensure_active_owner(db, owner)
    rule = await owned_rule(db, rule_id, owner.id, write=True)
    rule.enabled = False
    rule.archived_at = rule.updated_at = datetime.now(UTC)
    record_audit(db, actor_id=owner.id, action="rule.archived", subject="rule", resource_id=rule.id)
    await db.commit()


@router.post("/rules/{rule_id}/dry-run")
async def simulate(
    rule_id: UUID,
    body: DryRun,
    db: DatabaseSession,
    owner: ClientUser,
) -> Simulation:
    rule = await owned_rule(db, rule_id, owner.id)
    draft = await configuration(db, rule)
    device = await device_for_owner(db, draft.device_id, owner.id)
    evaluation = assess(draft, await definitions(db, device.profile_id), body.values)
    if evaluation is None:
        raise HTTPException(409, "Le profil de la source a changé.")
    outcome = decision(
        evaluation.matched,
        rule.last_match,
        utc(rule.last_fired_at) if rule.last_fired_at else None,
        datetime.now(UTC),
        rule.cooldown_seconds,
    )
    return Simulation(
        **evaluation.model_dump(),
        decision=outcome,
        actions=draft.actions if outcome == "TRIGGERED" else [],
    )


@router.get("/rules/{rule_id}/executions")
async def executions(
    rule_id: UUID,
    db: DatabaseSession,
    owner: ClientUser,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[ExecutionView]:
    rule = await owned_rule(db, rule_id, owner.id)
    items = (
        await db.scalars(
            select(RuleExecution)
            .where(RuleExecution.rule_id == rule.id)
            .order_by(RuleExecution.executed_at.desc(), RuleExecution.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    actions = defaultdict(list)
    rows = await db.execute(
        select(
            ActionExecution,
            Command.status,
            NotificationDelivery.status,
            NotificationDelivery.last_error,
        )
        .outerjoin(Command, Command.id == ActionExecution.command_id)
        .outerjoin(NotificationDelivery, NotificationDelivery.notification_id == ActionExecution.id)
        .where(ActionExecution.execution_id.in_([item.id for item in items]))
        .order_by(ActionExecution.position)
    )
    for item, command_status, delivery_status, last_error in rows:
        actions[item.execution_id].append(
            ActionResult(
                kind=item.kind,
                status=command_status or delivery_status or item.status,
                detail=item.detail or last_error,
                resource_id=item.command_id,
            )
        )
    return [
        ExecutionView(
            id=item.id,
            event_id=item.event_id,
            executed_at=item.executed_at,
            outcome=item.outcome,
            actions=actions[item.id],
            configuration=item.configuration,
            evaluation=item.evaluation,
        )
        for item in items
    ]
