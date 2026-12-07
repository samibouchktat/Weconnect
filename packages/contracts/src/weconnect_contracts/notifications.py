from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel


class NotificationRef(BaseModel):
    recipient_id: UUID
    notification_id: UUID


class NotificationEvent(BaseModel):
    event_id: UUID
    schema_version: Literal[1] = 1
    timestamp: AwareDatetime
    correlation_id: UUID
    payload: NotificationRef


class NotificationCreated(NotificationEvent):
    event_type: Literal["notification.created"] = "notification.created"


class NotificationRequested(NotificationEvent):
    event_type: Literal["notification.requested"] = "notification.requested"


class NotificationFinished(NotificationEvent):
    event_type: Literal["notification.sent", "notification.failed"]
