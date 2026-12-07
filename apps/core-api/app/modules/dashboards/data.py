from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.commands.models import Command
from app.modules.dashboards.schemas import BindingData, Point, WidgetData, WidgetDraft
from app.modules.dashboards.service import command_ready, references
from app.modules.devices.service import effective_status
from app.modules.protocols.models import Protocol
from app.modules.telemetry.models import TelemetryRecord


async def recent_points(db: AsyncSession, bindings: dict[tuple, int]) -> dict[tuple, list[Point]]:
    if not bindings:
        return {}
    record = TelemetryRecord
    group = (record.device_id, record.telemetry_definition_id)
    query = (
        select(
            record.device_id,
            record.telemetry_definition_id,
            record.measured_at,
            record.value,
            func.row_number()
            .over(
                partition_by=group,
                order_by=(record.measured_at.desc(), record.id.desc()),
            )
            .label("rank"),
        )
        .where(tuple_(*group).in_(bindings))
        .subquery()
    )
    rows = await db.execute(select(query).where(query.c.rank <= 40).order_by(query.c.rank))
    points = defaultdict(list)
    for row in rows:
        key = (row.device_id, row.telemetry_definition_id)
        if row.rank <= bindings[key]:
            points[key].append(Point(measured_at=row.measured_at, value=row.value))
    return points


async def command_states(db: AsyncSession, pairs: set[tuple]) -> dict[tuple, str]:
    if not pairs:
        return {}
    group = (Command.device_id, Command.profile_id, Command.command_key)
    query = (
        select(
            *group,
            Command.status,
            func.row_number()
            .over(partition_by=group, order_by=(Command.created_at.desc(), Command.id.desc()))
            .label("rank"),
        )
        .where(tuple_(*group).in_(pairs))
        .subquery()
    )
    return {
        (row.device_id, row.profile_id, row.command_key): row.status
        for row in await db.execute(select(query).where(query.c.rank == 1))
    }


async def load_data(
    db: AsyncSession, widgets: list[WidgetDraft], owner_id: UUID
) -> list[WidgetData]:
    devices, telemetry, commands = await references(db, widgets, owner_id)
    protocols = {
        item.id: item
        for item in await db.scalars(
            select(Protocol).where(Protocol.id.in_({item.protocol_id for item in devices.values()}))
        )
    }
    lookback = {}
    state_pairs = set()
    for widget in widgets:
        for binding in widget.bindings:
            device = devices.get(binding.device_id)
            if device is None or device.archived_at is not None:
                continue
            measurement = (
                telemetry.get(binding.definition_id) if binding.kind == "TELEMETRY" else None
            )
            if measurement is not None and measurement.profile_id == device.profile_id:
                key = (device.id, measurement.id)
                lookback[key] = max(
                    lookback.get(key, 1), 40 if widget.kind in {"LINE", "MAP"} else 1
                )
            command = commands.get(binding.definition_id) if binding.kind == "COMMAND" else None
            if command is not None and command.profile_id == device.profile_id:
                state_pairs.add((device.id, device.profile_id, command.key))
    points = await recent_points(db, lookback)
    states = await command_states(db, state_pairs)
    now = datetime.now(UTC)
    result = []
    for widget in widgets:
        readings = []
        for binding in widget.bindings:
            device = devices.get(binding.device_id)
            if device is None or device.archived_at is not None:
                readings.append(BindingData(available=False))
                continue
            if binding.kind == "DEVICE_STATUS":
                readings.append(
                    BindingData(
                        available=True,
                        device_name=device.name,
                        status=effective_status(device, now),
                    )
                )
            elif binding.kind == "TELEMETRY":
                definition = telemetry.get(binding.definition_id)
                current = definition is not None and definition.profile_id == device.profile_id
                readings.append(
                    BindingData(
                        available=current,
                        device_name=device.name,
                        label=definition.label if current else None,
                        unit=definition.unit if current else None,
                        points=points.get((device.id, binding.definition_id), [])[
                            : (40 if widget.kind in {"LINE", "MAP"} else 1)
                        ],
                    )
                )
            else:
                definition = commands.get(binding.definition_id)
                current = definition is not None and definition.profile_id == device.profile_id
                integer_control = current and any(
                    row["key"] == binding.parameter_key and row["data_type"] == "INTEGER"
                    for row in definition.parameters
                )
                readings.append(
                    BindingData(
                        increment=1 if integer_control else None,
                        available=current
                        and command_ready(device, protocols.get(device.protocol_id)),
                        device_name=device.name,
                        label=definition.label if current else None,
                        command_status=states.get((device.id, device.profile_id, definition.key))
                        if current
                        else None,
                    )
                )
        result.append(WidgetData(id=widget.id, bindings=readings))
    return result
