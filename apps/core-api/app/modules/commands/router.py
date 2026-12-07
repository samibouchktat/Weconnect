from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from weconnect_contracts.events import CommandEnvelope

from app.core.session import DatabaseSession
from app.modules.commands.models import Command, State
from app.modules.commands.schemas import CommandCreate, CommandView
from app.modules.commands.service import available_for_delivery, create, envelope
from app.modules.device_credentials.router import authenticate_service
from app.modules.devices.models import Device
from app.modules.devices.router import ClientUser
from app.modules.devices.service import owned_device

router = APIRouter(tags=["Commandes"])
internal = APIRouter(
    prefix="/internal/v1/commands",
    dependencies=[Depends(authenticate_service)],
    include_in_schema=False,
)


@router.post("/devices/{device_id}/commands", status_code=202)
async def request_command(
    device_id: UUID, body: CommandCreate, db: DatabaseSession, actor: ClientUser
) -> CommandView:
    device = await owned_device(db, device_id, actor.id, lock=True)
    command = await create(db, device, actor, body)
    await db.commit()
    return CommandView.model_validate(command)


@router.get("/devices/{device_id}/commands")
async def history(
    device_id: UUID,
    db: DatabaseSession,
    actor: ClientUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    status: State | None = None,
) -> list[CommandView]:
    await owned_device(db, device_id, actor.id)
    query = select(Command).where(Command.device_id == device_id)
    if status is not None:
        query = query.where(Command.status == status)
    rows = await db.scalars(
        query.order_by(Command.created_at.desc(), Command.id.desc()).offset(offset).limit(limit)
    )
    return [CommandView.model_validate(item) for item in rows]


@router.get("/commands/{command_id}")
async def detail(command_id: UUID, db: DatabaseSession, actor: ClientUser) -> CommandView:
    command = await db.scalar(
        select(Command)
        .join(Device, Command.device_id == Device.id)
        .where(Command.id == command_id, Device.owner_id == actor.id)
    )
    if command is None:
        raise HTTPException(404, "Commande introuvable.")
    return CommandView.model_validate(command)


@internal.get("/{command_id}/delivery")
async def delivery(command_id: UUID, db: DatabaseSession) -> CommandEnvelope:
    command = await db.scalar(available_for_delivery().where(Command.id == command_id))
    if command is None:
        raise HTTPException(404, "Commande indisponible.")
    return envelope(command)


@internal.get("/{command_id}/devices/{device_id}", status_code=204)
async def ack_target(command_id: UUID, device_id: UUID, db: DatabaseSession) -> None:
    member = await db.scalar(
        select(Command.id).where(Command.id == command_id, Command.device_id == device_id)
    )
    if member is None:
        raise HTTPException(404, "Commande introuvable.")
