from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.notifications import (
    NotificationCreated,
    NotificationRef,
    NotificationRequested,
)

from app.modules.notifications.models import Notification, NotificationDelivery
from app.modules.outbox import enqueue
from app.modules.rules.schemas import NotificationAction
from app.modules.users.models import User


async def request_notification(
    db: AsyncSession,
    action: NotificationAction,
    action_id: UUID,
    owner: User,
    rule_name: str,
    device_name: str,
    now: datetime,
    correlation_id: UUID,
) -> str:
    internal = action.kind == "IN_APP"
    status = "ACCEPTED" if internal else "PENDING" if owner.email_verified else "FAILED"
    db.add(
        Notification(
            id=action_id,
            recipient_id=owner.id,
            rule_name=rule_name,
            device_name=device_name,
            severity=action.severity,
            title=action.title,
            message=action.message,
            created_at=now,
        )
    )
    await db.flush()
    db.add(
        NotificationDelivery(
            notification_id=action_id,
            channel=action.kind,
            status=status,
            attempts=0,
            requested_email=owner.email if not internal and owner.email_verified else None,
            next_attempt_at=now,
            updated_at=now,
            last_error="EMAIL_UNVERIFIED" if status == "FAILED" else None,
        )
    )
    if status != "FAILED":
        event = NotificationCreated if internal else NotificationRequested
        enqueue(
            db,
            event(
                event_id=uuid4(),
                timestamp=now,
                correlation_id=correlation_id,
                payload=NotificationRef(recipient_id=owner.id, notification_id=action_id),
            ),
        )
    return status
