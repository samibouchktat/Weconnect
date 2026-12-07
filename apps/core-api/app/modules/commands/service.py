from datetime import UTC, datetime, timedelta
from json import dumps
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import JsonValue
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.commands import (
    CommandDeliveryResult,
    CommandRequested,
    CommandUpdate,
    CommandUpdated,
)
from weconnect_contracts.events import CommandEnvelope, EventEnvelope

from app.modules.audit import record_audit
from app.modules.auth.sessions import utc
from app.modules.commands.models import ACTIVE_STATES, Command, State
from app.modules.commands.schemas import CommandCreate
from app.modules.device_profiles.models import CommandDefinition
from app.modules.device_profiles.schemas import ParameterInput
from app.modules.devices.models import Device, DeviceStatus
from app.modules.outbox import enqueue
from app.modules.protocols.models import Protocol
from app.modules.telemetry.models import ProcessedEvent
from app.modules.telemetry.validation import value_matches
from app.modules.users.models import AccountStatus, Role, User


def envelope(command: Command) -> CommandEnvelope:
    return CommandEnvelope(
        command_id=command.id,
        device_id=command.device_id,
        protocol_id=command.protocol_id,
        command_key=command.command_key,
        parameters=command.parameters,
        expires_at=utc(command.expires_at),
    )


def updated(db: AsyncSession, command: Command, now: datetime) -> None:
    enqueue(
        db,
        CommandUpdated(
            event_id=uuid4(),
            timestamp=now,
            correlation_id=command.id,
            payload=CommandUpdate(
                command_id=command.id,
                device_id=command.device_id,
                status=command.status,
                completed_at=utc(command.completed_at) if command.completed_at else None,
            ),
        ),
    )
    record_audit(
        db,
        actor_id=None,
        action=f"command.{command.status.lower()}",
        subject="command",
        resource_id=command.id,
        correlation_id=command.id,
    )


def validate_parameters(definition: CommandDefinition, parameters: dict[str, JsonValue]) -> None:
    checked_parameters = (ParameterInput.model_validate(entry) for entry in definition.parameters)
    rules = {param.key: param for param in checked_parameters}
    if parameters.keys() - rules.keys():
        raise HTTPException(422, "Des paramètres sont inconnus pour cette commande.")
    for key, rule in rules.items():
        if key not in parameters:
            if rule.required:
                raise HTTPException(422, f"Le paramètre {key} est requis.")
        elif not value_matches(parameters[key], rule.data_type, rule.constraints.model_dump()):
            raise HTTPException(422, f"Le paramètre {key} ne respecte pas sa définition.")


async def create(
    db: AsyncSession,
    device: Device,
    owner: User,
    body: CommandCreate,
    *,
    source: Literal["MANUAL", "AUTOMATION"] = "MANUAL",
) -> Command:
    if body.request_id is not None:
        existing = await db.scalar(
            select(Command).where(
                Command.device_id == device.id, Command.request_id == body.request_id
            )
        )
        if existing is not None:
            same = (
                existing.command_key == body.command_key
                and dumps(existing.parameters, sort_keys=True)
                == dumps(body.parameters, sort_keys=True)
                and existing.expires_at - existing.created_at == timedelta(seconds=body.expires_in)
            )
            if not same:
                raise HTTPException(409, "Cette référence d’envoi est déjà utilisée.")
            return existing

    if device.archived_at is not None or device.status == DeviceStatus.DISABLED:
        raise HTTPException(409, "Cet équipement est désactivé ou archivé.")
    protocol = await db.scalar(
        select(Protocol).where(Protocol.id == device.protocol_id).with_for_update()
    )
    if protocol is None or not protocol.enabled or "commands" not in protocol.capabilities:
        raise HTTPException(409, "Les commandes sont indisponibles pour ce protocole.")
    definition = await db.scalar(
        select(CommandDefinition).where(
            CommandDefinition.profile_id == device.profile_id,
            CommandDefinition.key == body.command_key,
        )
    )
    if definition is None:
        raise HTTPException(404, "Commande absente de la version du profil.")
    validate_parameters(definition, body.parameters)

    now = datetime.now(UTC)
    command = Command(
        id=uuid4(),
        device_id=device.id,
        profile_id=device.profile_id,
        protocol_id=device.protocol_id,
        actor_id=owner.id,
        request_id=body.request_id,
        command_key=definition.key,
        command_label=definition.label,
        parameters=body.parameters,
        status=State.PENDING,
        source=source,
        created_at=now,
        expires_at=now + timedelta(seconds=body.expires_in),
    )
    db.add(command)
    enqueue(
        db,
        CommandRequested(
            event_id=uuid4(), timestamp=now, correlation_id=command.id, payload=envelope(command)
        ),
    )
    record_audit(
        db,
        actor_id=owner.id,
        action="command.requested",
        subject="command",
        resource_id=command.id,
        correlation_id=command.id,
    )
    return command


def available_for_delivery():
    return (
        select(Command)
        .join(Device, Command.device_id == Device.id)
        .join(User, Device.owner_id == User.id)
        .join(Protocol, Device.protocol_id == Protocol.id)
        .where(
            Device.archived_at.is_(None),
            Device.status != DeviceStatus.DISABLED,
            Device.profile_id == Command.profile_id,
            Device.protocol_id == Command.protocol_id,
            User.role == Role.CLIENT,
            User.status == AccountStatus.ACTIVE,
            Protocol.enabled.is_(True),
            Command.status.in_(ACTIVE_STATES),
            Command.expires_at > datetime.now(UTC),
        )
    )


async def apply_transport_result(
    db: AsyncSession, event: EventEnvelope, result: CommandDeliveryResult
) -> None:
    command = await db.scalar(
        select(Command).where(Command.id == result.command_id).with_for_update()
    )
    if command is None or await db.get(ProcessedEvent, event.event_id) is not None:
        return
    now = datetime.now(UTC)
    is_ack = event.event_type == "command.acknowledged"
    decision = "IGNORED"
    if command.device_id != event.device_id:
        decision = "REJECTED"
        record_audit(
            db,
            actor_id=None,
            action="command.foreign_result",
            subject="command",
            resource_id=command.id,
            result="DENIED",
            correlation_id=command.id,
        )
    elif event.timestamp >= utc(command.expires_at) or command.status == State.EXPIRED:
        if is_ack:
            record_audit(
                db,
                actor_id=None,
                action="command.late_ack",
                subject="command",
                resource_id=command.id,
                result="IGNORED",
                correlation_id=command.id,
            )
    elif is_ack and command.status in ACTIVE_STATES:
        command.dispatched_at = command.dispatched_at or event.timestamp
        command.status = State.SUCCEEDED if result.success else State.FAILED
        command.completed_at = event.timestamp
        decision = "ACCEPTED"
        updated(db, command, now)
    elif not is_ack and command.status == State.PENDING:
        command.dispatched_at = event.timestamp
        command.status = State.DISPATCHED
        decision = "ACCEPTED"
        updated(db, command, now)
    db.add(ProcessedEvent(event_id=event.event_id, result=decision, processed_at=now))


async def expire_due(db: AsyncSession) -> None:
    now = datetime.now(UTC)
    due = await db.scalars(
        select(Command)
        .where(Command.status.in_(ACTIVE_STATES), Command.expires_at <= now)
        .order_by(Command.expires_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    for command in due:
        command.status = State.EXPIRED
        command.completed_at = now
        updated(db, command, now)
