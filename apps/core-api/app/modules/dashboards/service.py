from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.commands.service import validate_parameters
from app.modules.dashboards.models import Dashboard, Widget, WidgetBinding
from app.modules.dashboards.schemas import (
    Binding,
    DashboardDraft,
    DashboardSummary,
    DashboardView,
    Layout,
    WidgetDraft,
)
from app.modules.device_profiles.models import CommandDefinition, TelemetryDefinition
from app.modules.device_profiles.schemas import ParameterInput
from app.modules.devices.models import Device, DeviceStatus
from app.modules.protocols.models import Protocol

NUMERIC = {"NUMBER", "INTEGER"}


async def owned_dashboard(
    db: AsyncSession, dashboard_id: UUID, owner_id: UUID, *, lock: bool = False
) -> Dashboard:
    query = select(Dashboard).where(Dashboard.id == dashboard_id, Dashboard.owner_id == owner_id)
    item = await db.scalar(query.with_for_update(read=not lock))
    if item is None:
        raise HTTPException(404, "Tableau de bord introuvable.")
    return item


async def load_widgets(db: AsyncSession, dashboard_id: UUID) -> list[WidgetDraft]:
    widgets = await db.scalars(
        select(Widget).where(Widget.dashboard_id == dashboard_id).order_by(Widget.y, Widget.x)
    )
    bindings = await db.scalars(
        select(WidgetBinding)
        .where(WidgetBinding.dashboard_id == dashboard_id)
        .order_by(WidgetBinding.position)
    )
    by_widget = defaultdict(list)
    for entry in bindings:
        by_widget[entry.widget_id].append(
            Binding(
                kind=entry.kind,
                device_id=entry.device_id,
                definition_id=entry.telemetry_id or entry.command_id,
                parameter_key=entry.parameter_key,
                parameters=entry.parameters,
            )
        )
    return [
        WidgetDraft(
            id=item.id,
            kind=item.kind,
            title=item.title,
            options=item.options,
            layout=Layout(x=item.x, y=item.y, width=item.width, height=item.height),
            bindings=by_widget[item.id],
        )
        for item in widgets
    ]


def summary(board: Dashboard, count: int) -> DashboardSummary:
    return DashboardSummary(
        id=board.id,
        name=board.name,
        description=board.description,
        revision=board.revision,
        updated_at=board.updated_at,
        widget_count=count,
    )


async def view(db: AsyncSession, board: Dashboard) -> DashboardView:
    widgets = await load_widgets(db, board.id)
    return DashboardView(**summary(board, len(widgets)).model_dump(), widgets=widgets)


async def references(db: AsyncSession, widgets: list[WidgetDraft], owner_id: UUID):
    all_bindings = [binding for widget in widgets for binding in widget.bindings]
    devices = {
        item.id: item
        for item in await db.scalars(
            select(Device).where(
                Device.owner_id == owner_id,
                Device.id.in_({item.device_id for item in all_bindings}),
            )
        )
    }
    telemetry = {
        item.id: item
        for item in await db.scalars(
            select(TelemetryDefinition).where(
                TelemetryDefinition.id.in_(
                    {item.definition_id for item in all_bindings if item.kind == "TELEMETRY"}
                )
            )
        )
    }
    commands = {
        item.id: item
        for item in await db.scalars(
            select(CommandDefinition).where(
                CommandDefinition.id.in_(
                    {item.definition_id for item in all_bindings if item.kind == "COMMAND"}
                )
            )
        )
    }
    return devices, telemetry, commands


def command_values(widget: WidgetDraft, binding: Binding, definition: CommandDefinition):
    parameters = {
        item.key: item
        for item in (ParameterInput.model_validate(row) for row in definition.parameters)
    }
    if widget.kind == "BUTTON":
        if binding.parameter_key is not None:
            raise HTTPException(422, "Un bouton utilise des paramètres fixes.")
        validate_parameters(definition, binding.parameters)
        return
    rule = parameters.get(binding.parameter_key)
    if rule is None or rule.key in binding.parameters:
        raise HTTPException(422, "Sélectionnez le paramètre contrôlé par le widget.")
    if widget.kind == "SWITCH":
        if rule.data_type != "BOOLEAN":
            raise HTTPException(422, "Un interrupteur exige un paramètre booléen.")
        validate_parameters(definition, {**binding.parameters, rule.key: True})
        return
    if rule.data_type not in NUMERIC:
        raise HTTPException(422, "Un curseur exige un paramètre numérique.")
    for bound in (widget.options.minimum, widget.options.maximum):
        if rule.data_type == "INTEGER":
            if bound is None or not bound.is_integer():
                raise HTTPException(422, "Le curseur entier exige des bornes entières.")
            bound = int(bound)
        validate_parameters(definition, {**binding.parameters, rule.key: bound})


async def verify_widgets(
    db: AsyncSession, widgets: list[WidgetDraft], owner_id: UUID, previous: list[WidgetDraft]
) -> None:
    devices, telemetry, commands = await references(db, widgets, owner_id)
    previous_widgets = {widget.id: widget for widget in previous}
    for widget in widgets:
        old = previous_widgets.get(widget.id)
        for index, binding in enumerate(widget.bindings):
            device = devices.get(binding.device_id)
            if device is None:
                raise HTTPException(404, "Équipement de liaison introuvable.")
            definitions = telemetry if binding.kind == "TELEMETRY" else commands
            definition = definitions.get(binding.definition_id)
            broken = device.archived_at is not None or (
                binding.definition_id is not None
                and (definition is None or definition.profile_id != device.profile_id)
            )
            if broken:
                historical = (
                    old is not None
                    and old.kind == widget.kind
                    and old.options == widget.options
                    and index < len(old.bindings)
                    and old.bindings[index] == binding
                )
                if not historical:
                    raise HTTPException(
                        422, "Une liaison doit viser une source active du profil actuel."
                    )
                continue
            if isinstance(definition, TelemetryDefinition):
                if widget.kind in {"LINE", "GAUGE"} and definition.data_type not in NUMERIC:
                    raise HTTPException(422, "Cette visualisation exige une mesure numérique.")
                if widget.kind == "MAP" and definition.data_type != "LOCATION":
                    raise HTTPException(422, "La carte exige une mesure GPS.")
                if widget.kind == "KPI" and definition.data_type == "LOCATION":
                    raise HTTPException(422, "Utilisez une carte pour une mesure GPS.")
                if widget.kind == "SWITCH" and (
                    definition.data_type != "BOOLEAN"
                    or binding.device_id != widget.bindings[0].device_id
                ):
                    raise HTTPException(
                        422, "Le retour d’état doit être un booléen du même équipement."
                    )
            if isinstance(definition, CommandDefinition):
                command_values(widget, binding, definition)


async def save_widgets(db: AsyncSession, board: Dashboard, widgets: list[WidgetDraft]) -> None:
    await db.execute(delete(WidgetBinding).where(WidgetBinding.dashboard_id == board.id))
    await db.execute(delete(Widget).where(Widget.dashboard_id == board.id))
    for widget in widgets:
        db.add(
            Widget(
                dashboard_id=board.id,
                id=widget.id,
                kind=widget.kind,
                title=widget.title,
                options=widget.options.model_dump(),
                **widget.layout.model_dump(),
            )
        )
        for position, binding in enumerate(widget.bindings):
            db.add(
                WidgetBinding(
                    dashboard_id=board.id,
                    widget_id=widget.id,
                    position=position,
                    device_id=binding.device_id,
                    kind=binding.kind,
                    telemetry_id=binding.definition_id if binding.kind == "TELEMETRY" else None,
                    command_id=binding.definition_id if binding.kind == "COMMAND" else None,
                    parameter_key=binding.parameter_key,
                    parameters=binding.parameters,
                )
            )
    await db.flush()


def change_metadata(board: Dashboard, draft: DashboardDraft) -> None:
    board.name = draft.name
    board.description = draft.description
    board.updated_at = datetime.now(UTC)


async def active_command(db: AsyncSession, binding: Binding, device: Device) -> CommandDefinition:
    definition = await db.get(CommandDefinition, binding.definition_id)
    if (
        definition is None
        or definition.profile_id != device.profile_id
        or device.archived_at is not None
        or device.status == DeviceStatus.DISABLED
    ):
        raise HTTPException(409, "La source de commande est indisponible.")
    return definition


def command_ready(device: Device, protocol: Protocol | None) -> bool:
    return bool(
        protocol
        and protocol.enabled
        and "commands" in protocol.capabilities
        and device.status != DeviceStatus.DISABLED
    )
