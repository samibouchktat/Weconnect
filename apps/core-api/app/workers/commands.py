import asyncio
import logging
from uuid import uuid4

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from weconnect_contracts.commands import CommandDeliveryResult
from weconnect_contracts.events import EventEnvelope

from app.modules.commands.service import apply_transport_result, expire_due

logger = logging.getLogger(__name__)
STREAM = "iot.acks"
GROUP = "core-commands"


async def apply(engine: AsyncEngine, redis: Redis, entry_id: bytes, fields: dict) -> None:
    try:
        event = EventEnvelope.model_validate_json(fields[b"envelope"])
        result = CommandDeliveryResult.model_validate(event.payload)
        valid = (event.event_type == "command.acknowledged" and result.success is not None) or (
            event.event_type == "command.dispatched" and result.success is None
        )
    except (ValidationError, KeyError):
        valid = False
    if valid:
        async with AsyncSession(engine) as db, db.begin():
            await apply_transport_result(db, event, result)
        await redis.xack(STREAM, GROUP, entry_id)
    else:
        await reject(redis, entry_id, "invalid_result")


async def reject(redis: Redis, entry_id: bytes, reason: str) -> None:
    async with redis.pipeline(transaction=True) as pipe:
        pipe.xadd("iot.acks.dead", {"source_id": entry_id, "reason": reason})
        pipe.xack(STREAM, GROUP, entry_id)
        await pipe.execute()


async def consume(engine: AsyncEngine, redis: Redis) -> None:
    consumer = uuid4().hex
    cursor = "0-0"
    while True:
        try:
            async with AsyncSession(engine) as db, db.begin():
                await expire_due(db)
            try:
                await redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
            except ResponseError as error:
                if not str(error).startswith("BUSYGROUP"):
                    raise
            cursor, claimed, _ = await redis.xautoclaim(
                STREAM, GROUP, consumer, min_idle_time=5000, start_id=cursor, count=10
            )
            for entry_id, fields in claimed:
                detail = await redis.xpending_range(STREAM, GROUP, entry_id, entry_id, 1)
                if detail and detail[0]["times_delivered"] > 5:
                    await reject(redis, entry_id, "retry_limit")
                else:
                    await apply(engine, redis, entry_id, fields)
            incoming = await redis.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=10, block=1000)
            for _, batch in incoming:
                for entry_id, fields in batch:
                    await apply(engine, redis, entry_id, fields)
        except (RedisError, SQLAlchemyError, OSError) as error:
            logger.warning("command_consumer_retry reason=%s", type(error).__name__)
            await asyncio.sleep(1)
