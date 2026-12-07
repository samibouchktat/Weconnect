import asyncio
from datetime import UTC, datetime
from secrets import token_urlsafe
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials
from jwt import InvalidTokenError
from pydantic import BaseModel, TypeAdapter, ValidationError, model_validator
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.commands import CommandUpdated
from weconnect_contracts.notifications import NotificationCreated
from weconnect_contracts.telemetry import TelemetryValidated

from app.core.session import DatabaseSession
from app.modules.auth.dependencies import SecurityConfig, bearer, session_active, unauthorized
from app.modules.auth.security import decode_access, digest_token
from app.modules.dashboards.models import Dashboard, WidgetBinding
from app.modules.dashboards.service import owned_dashboard
from app.modules.devices.models import Device
from app.modules.devices.router import ClientUser
from app.modules.devices.service import owned_device
from app.modules.users.models import AccountStatus, Role, User
from app.modules.users.schemas import InputModel

router = APIRouter(tags=["Temps réel"])
TICKET_TTL = 30
STREAM = "core.events"
live_events = TypeAdapter(TelemetryValidated | CommandUpdated | NotificationCreated)


class TicketRequest(InputModel):
    device_id: UUID | None = None
    dashboard_id: UUID | None = None
    notifications: Literal[True] | None = None

    @model_validator(mode="after")
    def single_scope(self) -> "TicketRequest":
        if (
            sum(
                value is not None
                for value in (self.device_id, self.dashboard_id, self.notifications)
            )
            != 1
        ):
            raise ValueError("Sélectionnez un abonnement.")
        return self


class TicketGrant(BaseModel):
    ticket: str
    expires_in: int


class Subscription(TicketRequest):
    owner_id: UUID
    family_id: UUID
    access_expires_at: datetime


def ticket_key(ticket: str) -> str:
    return "ws:telemetry:" + digest_token(ticket)


@router.post("/api/v1/ws-ticket", status_code=201)
async def grant(
    request: Request,
    body: TicketRequest,
    owner: ClientUser,
    db: DatabaseSession,
    settings: SecurityConfig,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> TicketGrant:
    if body.device_id is not None:
        await owned_device(db, body.device_id, owner.id)
    elif body.dashboard_id is not None:
        await owned_dashboard(db, body.dashboard_id, owner.id)
    if credentials is None:
        raise unauthorized()
    try:
        claims = decode_access(settings, credentials.credentials)
    except InvalidTokenError:
        raise unauthorized() from None
    ticket = token_urlsafe(32)
    subscription = Subscription(
        owner_id=owner.id,
        device_id=body.device_id,
        dashboard_id=body.dashboard_id,
        notifications=body.notifications,
        family_id=UUID(claims["sid"]),
        access_expires_at=datetime.fromtimestamp(claims["exp"], UTC),
    )
    try:
        await request.app.state.resources.redis.set(
            ticket_key(ticket), subscription.model_dump_json(), ex=TICKET_TTL
        )
    except RedisError:
        raise HTTPException(503, "Temps réel indisponible.") from None
    return TicketGrant(ticket=ticket, expires_in=TICKET_TTL)


async def authorized(connection: WebSocket, subscription: Subscription) -> set[UUID] | None:
    if subscription.access_expires_at <= datetime.now(UTC):
        return None
    database = connection.app.state.resources.database
    async with AsyncSession(database) as db:
        owner = await db.get(User, subscription.owner_id)
        if owner is None or owner.role != Role.CLIENT or owner.status != AccountStatus.ACTIVE:
            return None
        if not await session_active(db, owner.id, subscription.family_id):
            return None
        if subscription.device_id is not None:
            device = await db.scalar(
                select(Device.id).where(
                    Device.id == subscription.device_id, Device.owner_id == owner.id
                )
            )
            return {device} if device is not None else None
        if subscription.notifications:
            return set()
        board = await db.scalar(
            select(Dashboard.id).where(
                Dashboard.id == subscription.dashboard_id, Dashboard.owner_id == owner.id
            )
        )
        if board is None:
            return None
        ids = await db.scalars(
            select(WidgetBinding.device_id)
            .join(Device, WidgetBinding.device_id == Device.id)
            .where(
                WidgetBinding.dashboard_id == board,
                Device.owner_id == owner.id,
                Device.archived_at.is_(None),
            )
            .distinct()
        )
        return set(ids)


@router.websocket("/ws")
async def events(socket: WebSocket) -> None:
    settings = socket.app.state.security_settings
    origins = {origin for origin in (settings.app_origin, settings.dev_frontend_origin) if origin}
    if socket.headers.get("origin") not in origins:
        await socket.close(code=1008)
        return
    await socket.accept()
    redis = socket.app.state.resources.redis
    try:
        async with asyncio.timeout(5):
            ticket = await socket.receive_text()
        if len(ticket) != 43:
            await socket.close(code=1008)
            return
        raw = await redis.getdel(ticket_key(ticket))
        if raw is None:
            await socket.close(code=1008)
            return
        subscription = Subscription.model_validate_json(raw)
        tail = await redis.xrevrange(STREAM, count=1)
        cursor = tail[0][0] if tail else "0-0"
        if await authorized(socket, subscription) is None:
            await socket.close(code=1008)
            return
        await socket.send_json({"type": "subscribed"})
        while True:
            entries = await redis.xread({STREAM: cursor}, count=50, block=1000)
            device_ids = await authorized(socket, subscription)
            if device_ids is None:
                await socket.close(code=1008)
                return
            if not entries:
                await socket.send_json({"type": "heartbeat"})
            for _, batch in entries:
                for entry_id, fields in batch:
                    cursor = entry_id
                    try:
                        event = live_events.validate_json(fields[b"envelope"])
                    except (ValidationError, KeyError):
                        continue
                    if isinstance(event, NotificationCreated):
                        if (
                            subscription.notifications
                            and event.payload.recipient_id == subscription.owner_id
                        ):
                            await socket.send_json({"type": "notification.created"})
                        continue
                    if event.payload.device_id not in device_ids:
                        continue
                    if subscription.dashboard_id is not None:
                        await socket.send_json({"type": "dashboard.updated"})
                    else:
                        payload = event.model_dump(mode="json")
                        if isinstance(event, CommandUpdated):
                            await socket.send_json({"type": "command.updated", "command": payload})
                        else:
                            await socket.send_json(
                                {"type": "telemetry.updated", "telemetry": payload}
                            )
    except (TimeoutError, ValidationError):
        await socket.close(code=1008)
    except (RedisError, SQLAlchemyError):
        await socket.close(code=1013)
    except (WebSocketDisconnect, RuntimeError):
        return
