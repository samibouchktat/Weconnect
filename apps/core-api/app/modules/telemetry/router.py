from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, JsonValue
from sqlalchemy import and_, func, or_, select
from weconnect_contracts.telemetry import MeasurementKey

from app.core.session import DatabaseSession
from app.modules.device_profiles.models import TelemetryDefinition
from app.modules.devices.router import ClientUser
from app.modules.devices.service import owned_device
from app.modules.telemetry.models import TelemetryRecord

router = APIRouter(prefix="/devices/{device_id}/telemetry", tags=["Télémétrie"])


class MeasurementView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    telemetry_definition_id: UUID
    key: str
    value: JsonValue
    measured_at: datetime
    received_at: datetime


class History(BaseModel):
    items: list[MeasurementView]
    next_cursor: UUID | None


@router.get("")
async def history(
    device_id: UUID,
    db: DatabaseSession,
    owner: ClientUser,
    key: MeasurementKey | None = None,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: UUID | None = None,
) -> History:
    await owned_device(db, device_id, owner.id)
    if start is not None and end is not None and start > end:
        raise HTTPException(422, "La période est invalide.")
    record = TelemetryRecord
    filters = [record.device_id == device_id]
    if key is not None:
        filters.append(record.key == key)
    if start is not None:
        filters.append(record.measured_at >= start)
    if end is not None:
        filters.append(record.measured_at <= end)
    if cursor is not None:
        marker = await db.scalar(select(record).where(*filters, record.id == cursor))
        if marker is None:
            raise HTTPException(404, "Page introuvable.")
        filters.append(
            or_(
                record.measured_at < marker.measured_at,
                and_(record.measured_at == marker.measured_at, record.id < marker.id),
            )
        )
    rows = (
        await db.scalars(
            select(record)
            .where(*filters)
            .order_by(record.measured_at.desc(), record.id.desc())
            .limit(limit + 1)
        )
    ).all()
    return History(
        items=[MeasurementView.model_validate(row) for row in rows[:limit]],
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


@router.get("/latest")
async def latest(device_id: UUID, db: DatabaseSession, owner: ClientUser) -> list[MeasurementView]:
    device = await owned_device(db, device_id, owner.id)
    record = TelemetryRecord

    rank = (
        select(
            record.id,
            func.row_number()
            .over(
                partition_by=record.telemetry_definition_id,
                order_by=(record.measured_at.desc(), record.id.desc()),
            )
            .label("rank"),
        )
        .join(TelemetryDefinition, record.telemetry_definition_id == TelemetryDefinition.id)
        .where(record.device_id == device.id, TelemetryDefinition.profile_id == device.profile_id)
        .subquery()
    )
    rows = await db.scalars(
        select(record)
        .join(rank, record.id == rank.c.id)
        .where(rank.c.rank == 1)
        .order_by(record.key)
    )
    return [MeasurementView.model_validate(row) for row in rows]
