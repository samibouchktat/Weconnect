from collections import defaultdict
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.session import DatabaseSession
from app.modules.auth.dependencies import AdminUser
from app.modules.commands.schemas import CommandCreate, CommandView
from app.modules.commands.service import create
from app.modules.dashboards.data import load_data
from app.modules.dashboards.models import Dashboard, Widget
from app.modules.dashboards.schemas import (
    DashboardDraft,
    DashboardReplace,
    DashboardSummary,
    DashboardView,
    Source,
    WidgetAction,
    WidgetData,
)
from app.modules.dashboards.service import (
    active_command,
    change_metadata,
    load_widgets,
    owned_dashboard,
    save_widgets,
    summary,
    verify_widgets,
    view,
)
from app.modules.device_profiles.models import CommandDefinition, TelemetryDefinition
from app.modules.device_profiles.schemas import CommandView as DefinitionView
from app.modules.device_profiles.schemas import TelemetryView
from app.modules.devices.models import Device
from app.modules.devices.router import ClientUser
from app.modules.devices.service import owned_device

router = APIRouter(tags=["Dashboard Studio"])


class DashboardInventory(BaseModel):
    dashboards: int
    widgets: int
    owners: int


@router.get("/admin/dashboards")
async def inventory(db: DatabaseSession, _admin: AdminUser) -> DashboardInventory:
    board_count, owner_count = (
        await db.execute(
            select(func.count(Dashboard.id), func.count(Dashboard.owner_id.distinct()))
        )
    ).one()
    widget_count = await db.scalar(select(func.count()).select_from(Widget))
    return DashboardInventory(dashboards=board_count, widgets=widget_count, owners=owner_count)


@router.get("/dashboards")
async def list_dashboards(
    db: DatabaseSession,
    owner: ClientUser,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[DashboardSummary]:
    counts = (
        select(Widget.dashboard_id, func.count().label("count"))
        .group_by(Widget.dashboard_id)
        .subquery()
    )
    rows = await db.execute(
        select(Dashboard, func.coalesce(counts.c.count, 0))
        .outerjoin(counts, counts.c.dashboard_id == Dashboard.id)
        .where(Dashboard.owner_id == owner.id)
        .order_by(Dashboard.updated_at.desc(), Dashboard.id)
        .offset(offset)
        .limit(limit)
    )
    return [summary(board, count) for board, count in rows]


@router.post("/dashboards", status_code=201)
async def create_dashboard(
    body: DashboardDraft, db: DatabaseSession, owner: ClientUser
) -> DashboardView:
    await verify_widgets(db, body.widgets, owner.id, [])
    now = datetime.now(UTC)
    board = Dashboard(
        id=uuid4(),
        owner_id=owner.id,
        name=body.name,
        description=body.description,
        revision=1,
        created_at=now,
        updated_at=now,
    )
    db.add(board)
    await db.flush()
    await save_widgets(db, board, body.widgets)
    await db.commit()
    return DashboardView(**summary(board, len(body.widgets)).model_dump(), widgets=body.widgets)


@router.get("/dashboards/sources")
async def sources(
    db: DatabaseSession,
    owner: ClientUser,
    q: Annotated[str, Query(max_length=120)] = "",
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[Source]:
    query = select(Device).where(
        Device.owner_id == owner.id,
        Device.archived_at.is_(None),
        Device.name.icontains(q.strip(), autoescape=True),
    )
    devices = (
        await db.scalars(query.order_by(Device.name, Device.id).offset(offset).limit(limit))
    ).all()
    profiles = {device.profile_id for device in devices}
    telemetry = defaultdict(list)
    commands = defaultdict(list)
    for definition in await db.scalars(
        select(TelemetryDefinition)
        .where(TelemetryDefinition.profile_id.in_(profiles))
        .order_by(TelemetryDefinition.label)
    ):
        telemetry[definition.profile_id].append(TelemetryView.model_validate(definition))
    for definition in await db.scalars(
        select(CommandDefinition)
        .where(CommandDefinition.profile_id.in_(profiles))
        .order_by(CommandDefinition.label)
    ):
        commands[definition.profile_id].append(DefinitionView.model_validate(definition))
    return [
        Source(
            id=device.id,
            name=device.name,
            archived=False,
            telemetry=telemetry[device.profile_id],
            commands=commands[device.profile_id],
        )
        for device in devices
    ]


@router.get("/dashboards/{dashboard_id}")
async def get_dashboard(
    dashboard_id: UUID, db: DatabaseSession, owner: ClientUser
) -> DashboardView:
    return await view(db, await owned_dashboard(db, dashboard_id, owner.id))


@router.put("/dashboards/{dashboard_id}")
async def replace_dashboard(
    dashboard_id: UUID, body: DashboardReplace, db: DatabaseSession, owner: ClientUser
) -> DashboardView:
    board = await owned_dashboard(db, dashboard_id, owner.id, lock=True)
    if body.revision != board.revision:
        raise HTTPException(409, "Le tableau a changé. Rechargez-le avant de sauvegarder.")
    previous = await load_widgets(db, board.id)
    await verify_widgets(db, body.widgets, owner.id, previous)
    change_metadata(board, body)
    board.revision += 1
    await save_widgets(db, board, body.widgets)
    await db.commit()
    return DashboardView(**summary(board, len(body.widgets)).model_dump(), widgets=body.widgets)


@router.delete("/dashboards/{dashboard_id}", status_code=204)
async def delete_dashboard(dashboard_id: UUID, db: DatabaseSession, owner: ClientUser) -> None:
    board = await owned_dashboard(db, dashboard_id, owner.id, lock=True)
    await save_widgets(db, board, [])
    await db.delete(board)
    await db.commit()


@router.get("/dashboards/{dashboard_id}/data")
async def dashboard_data(
    dashboard_id: UUID, db: DatabaseSession, owner: ClientUser
) -> list[WidgetData]:
    board = await owned_dashboard(db, dashboard_id, owner.id)
    return await load_data(db, await load_widgets(db, board.id), owner.id)


@router.post("/dashboards/{dashboard_id}/widgets/{widget_id}/command", status_code=202)
async def send_from_widget(
    dashboard_id: UUID, widget_id: UUID, body: WidgetAction, db: DatabaseSession, owner: ClientUser
) -> CommandView:
    board = await owned_dashboard(db, dashboard_id, owner.id)
    if body.revision != board.revision:
        raise HTTPException(409, "Le tableau a changé. Rechargez-le avant d’envoyer la commande.")
    widget = next((item for item in await load_widgets(db, board.id) if item.id == widget_id), None)
    if widget is None or widget.kind not in {"BUTTON", "SWITCH", "SLIDER"}:
        raise HTTPException(404, "Widget de commande introuvable.")
    binding = widget.bindings[0]
    device = await owned_device(db, binding.device_id, owner.id, lock=True)
    definition = await active_command(db, binding, device)
    parameters = dict(binding.parameters)
    if widget.kind == "BUTTON":
        if body.value is not None:
            raise HTTPException(422, "Le bouton utilise ses paramètres enregistrés.")
    elif widget.kind == "SWITCH":
        if type(body.value) is not bool:
            raise HTTPException(422, "La valeur de l’interrupteur doit être booléenne.")
        parameters[binding.parameter_key] = body.value
    else:
        if (
            type(body.value) not in (int, float)
            or widget.options.minimum is None
            or widget.options.maximum is None
            or not widget.options.minimum <= body.value <= widget.options.maximum
        ):
            raise HTTPException(422, "La valeur est hors des bornes du curseur.")
        parameters[binding.parameter_key] = body.value
    draft = CommandCreate(
        command_key=definition.key,
        parameters=parameters,
        request_id=body.request_id,
    )
    command = await create(db, device, owner, draft)
    await db.commit()
    return CommandView.model_validate(command)
