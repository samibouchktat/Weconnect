from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from app.core.session import DatabaseSession
from app.modules.audit import AuditLog
from app.modules.auth.dependencies import AdminUser
from app.modules.notifications.models import NotificationDelivery

router = APIRouter(prefix="/admin", tags=["Audit et livraisons"])


class AuditEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    result: str
    correlation_id: UUID
    created_at: datetime


class DeliveryCounts(BaseModel):
    pending: int = 0
    retry_pending: int = 0
    accepted: int = 0
    failed: int = 0


class DeliveryOverview(BaseModel):
    since: datetime | None
    email: DeliveryCounts
    in_app: DeliveryCounts


@router.get("/audit")
async def audit_history(
    db: DatabaseSession,
    _admin: AdminUser,
    action: Annotated[str, Query(max_length=80)] = "",
    result: Annotated[Literal["SUCCESS", "DENIED", "FAILED", "IGNORED"] | None, Query()] = None,
    correlation_id: UUID | None = None,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[AuditEntry]:
    query = select(AuditLog)
    if action := action.strip():
        query = query.where(AuditLog.action.icontains(action, autoescape=True))
    if result is not None:
        query = query.where(AuditLog.result == result)
    if correlation_id is not None:
        query = query.where(AuditLog.correlation_id == correlation_id)
    entries = await db.scalars(
        query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(offset).limit(limit)
    )
    return [AuditEntry.model_validate(entry) for entry in entries]


@router.get("/notifications")
async def delivery_overview(
    db: DatabaseSession,
    _admin: AdminUser,
    hours: Annotated[int, Query(ge=0, le=720)] = 24,
) -> DeliveryOverview:
    since = datetime.now(UTC) - timedelta(hours=hours) if hours else None
    query = select(
        NotificationDelivery.channel, NotificationDelivery.status, func.count()
    ).group_by(NotificationDelivery.channel, NotificationDelivery.status)
    if since:
        query = query.where(NotificationDelivery.updated_at >= since)
    counts: dict[str, dict[str, int]] = {"EMAIL": {}, "IN_APP": {}}
    for channel, status, count in await db.execute(query):
        counts[channel][status.lower()] = count
    return DeliveryOverview(
        since=since,
        email=DeliveryCounts(**counts["EMAIL"]),
        in_app=DeliveryCounts(**counts["IN_APP"]),
    )
