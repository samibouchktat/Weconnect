from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.core.session import DatabaseSession
from app.modules.devices.router import ClientUser
from app.modules.notifications.models import Notification, NotificationDelivery
from app.modules.users.schemas import InputModel

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    message: str
    severity: str
    rule_name: str
    device_name: str
    created_at: datetime
    read_at: datetime | None


class NotificationPage(BaseModel):
    items: list[NotificationView]
    unread: int


class ReadState(InputModel):
    read: bool = Field(strict=True)


def inbox(owner: UUID):
    return (
        select(Notification)
        .join(NotificationDelivery)
        .where(
            Notification.recipient_id == owner,
            NotificationDelivery.channel == "IN_APP",
        )
    )


@router.get("")
async def notifications(
    db: DatabaseSession,
    owner: ClientUser,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> NotificationPage:
    query = inbox(owner.id)
    unread = await db.scalar(
        select(func.count()).select_from(query.where(Notification.read_at.is_(None)).subquery())
    )
    rows = await db.scalars(
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return NotificationPage(
        items=[NotificationView.model_validate(row) for row in rows], unread=unread
    )


@router.patch("/{notification_id}")
async def mark_read(
    notification_id: UUID,
    body: ReadState,
    db: DatabaseSession,
    owner: ClientUser,
) -> NotificationView:
    row = await db.scalar(
        inbox(owner.id).where(Notification.id == notification_id).with_for_update(of=Notification)
    )
    if row is None:
        raise HTTPException(404, "Notification introuvable.")
    row.read_at = (row.read_at or datetime.now(UTC)) if body.read else None
    await db.commit()
    return NotificationView.model_validate(row)
