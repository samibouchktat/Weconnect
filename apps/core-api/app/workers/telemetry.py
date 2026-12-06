import asyncio
import logging
from uuid import uuid4

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from weconnect_contracts.events import EventEnvelope
from weconnect_contracts.telemetry import IngressMeasurement

from app.modules.telemetry.service import store_measurements

logger = logging.getLogger(__name__)
STREAM = "iot.ingress"
GROUP = "core-telemetry"
DEAD_LETTER = "iot.ingress.dead"


async def process(engine: AsyncEngine, redis: Redis, entry_id: bytes, fields: dict) -> None:
    try:
        event = EventEnvelope.model_validate_json(fields[b"envelope"])
        if event.event_type != "telemetry.received":
            await redis.xack(STREAM, GROUP, entry_id)
            return
        payload = IngressMeasurement.model_validate(event.payload)
    except (ValidationError, KeyError):
        await dead_letter(redis, entry_id, "invalid_envelope")
        return
    async with AsyncSession(engine) as db, db.begin():
        await store_measurements(db, event, payload)
    await redis.xack(STREAM, GROUP, entry_id)


async def dead_letter(redis: Redis, entry_id: bytes, reason: str) -> None:
    async with redis.pipeline(transaction=True) as pipe:
        pipe.xadd(DEAD_LETTER, {"source_id": entry_id, "reason": reason})
        pipe.xack(STREAM, GROUP, entry_id)
        await pipe.execute()


async def consume(engine: AsyncEngine, redis: Redis) -> None:
    consumer = uuid4().hex
    claim_cursor = "0-0"
    while True:
        try:
            try:
                await redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
            except ResponseError as error:
                if not str(error).startswith("BUSYGROUP"):
                    raise
            while True:
                claim_cursor, pending, _ = await redis.xautoclaim(
                    STREAM,
                    GROUP,
                    consumer,
                    min_idle_time=15000,
                    start_id=claim_cursor,
                    count=10,
                )
                for entry_id, fields in pending:
                    details = await redis.xpending_range(STREAM, GROUP, entry_id, entry_id, 1)
                    if details and details[0]["times_delivered"] > 5:
                        await dead_letter(redis, entry_id, "retry_limit")
                    else:
                        await process(engine, redis, entry_id, fields)
                incoming = await redis.xreadgroup(
                    GROUP, consumer, {STREAM: ">"}, count=10, block=1000
                )
                for _, messages in incoming:
                    for entry_id, fields in messages:
                        await process(engine, redis, entry_id, fields)
        except (RedisError, SQLAlchemyError, OSError) as error:
            logger.warning("telemetry_consumer_retry reason=%s", type(error).__name__)
            await asyncio.sleep(1)
