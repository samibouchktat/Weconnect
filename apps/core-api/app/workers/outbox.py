import asyncio
import logging
from datetime import UTC, datetime, timedelta

from pydantic import TypeAdapter
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from weconnect_contracts.commands import CommandRequested, CommandUpdated
from weconnect_contracts.device_registry import DeviceChange, ProtocolStatusChange
from weconnect_contracts.notifications import (
    NotificationCreated,
    NotificationFinished,
    NotificationRequested,
)
from weconnect_contracts.telemetry import TelemetryValidated

from app.modules.auth.sessions import utc
from app.modules.outbox import OutboxEvent

logger = logging.getLogger(__name__)
events = TypeAdapter(
    DeviceChange
    | ProtocolStatusChange
    | TelemetryValidated
    | CommandRequested
    | CommandUpdated
    | NotificationCreated
    | NotificationRequested
    | NotificationFinished
)
STREAMS = {"command.requested": "iot.commands", "notification.requested": "core.notifications"}


async def relay_one(engine: AsyncEngine, redis: Redis) -> bool:
    now = datetime.now(UTC)
    async with AsyncSession(engine) as db, db.begin():
        event = await db.scalar(
            select(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None), OutboxEvent.next_attempt_at <= now)
            .order_by(OutboxEvent.next_attempt_at, OutboxEvent.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if event is None:
            return False

        event.attempts += 1
        try:
            payload = events.validate_python(
                {
                    "event_id": event.id,
                    "event_type": event.event_type,
                    "schema_version": event.schema_version,
                    "timestamp": utc(event.created_at),
                    "correlation_id": event.correlation_id,
                    "payload": event.payload,
                }
            )
            async with asyncio.timeout(4):
                await redis.xadd(
                    STREAMS.get(event.event_type, "core.events"),
                    {"envelope": payload.model_dump_json()},
                    idmp=("weconnect-device-registry", event.id.bytes),
                )
        except (RedisError, TimeoutError, ValueError) as exc:
            delay = min(300, 2 ** min(event.attempts, 9))
            event.next_attempt_at = now + timedelta(seconds=delay)
            logger.warning(
                "outbox_retry event_id=%s attempts=%s reason=%s",
                event.id,
                event.attempts,
                type(exc).__name__,
            )
        else:
            event.published_at = datetime.now(UTC)
    return True


async def relay_loop(engine: AsyncEngine, redis: Redis) -> None:
    while True:
        try:
            if await relay_one(engine, redis):
                continue
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("outbox_database_unavailable reason=%s", type(exc).__name__)
        await asyncio.sleep(1)
