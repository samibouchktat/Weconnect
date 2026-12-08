import asyncio
import logging
from uuid import uuid4

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from weconnect_contracts.telemetry import TelemetryValidated

from app.modules.rules.engine import process_event

logger = logging.getLogger(__name__)
STREAM = "core.events"
GROUP = "core-rules"
DEAD_LETTER = "core.rules.dead"


async def process(engine: AsyncEngine, redis: Redis, entry_id: bytes, fields: dict) -> None:
    try:
        event = TelemetryValidated.model_validate_json(fields[b"envelope"])
    except (KeyError, ValidationError):
        await redis.xack(STREAM, GROUP, entry_id)
        return
    async with AsyncSession(engine) as db, db.begin():
        await process_event(db, event)
    await redis.xack(STREAM, GROUP, entry_id)


async def consume(engine: AsyncEngine, redis: Redis) -> None:
    consumer = uuid4().hex
    cursor = "0-0"
    while True:
        try:
            try:
                await redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
            except ResponseError as error:
                if not str(error).startswith("BUSYGROUP"):
                    raise
            while True:
                cursor, pending, _ = await redis.xautoclaim(
                    STREAM,
                    GROUP,
                    consumer,
                    min_idle_time=15000,
                    start_id=cursor,
                    count=10,
                )
                for entry_id, fields in pending:
                    attempts = await redis.xpending_range(STREAM, GROUP, entry_id, entry_id, 1)
                    if attempts and attempts[0]["times_delivered"] > 5:
                        async with redis.pipeline(transaction=True) as pipe:
                            pipe.xadd(DEAD_LETTER, {"source_id": entry_id, "reason": "retry_limit"})
                            pipe.xack(STREAM, GROUP, entry_id)
                            await pipe.execute()
                    else:
                        await process(engine, redis, entry_id, fields)
                incoming = await redis.xreadgroup(
                    GROUP,
                    consumer,
                    {STREAM: ">"},
                    count=10,
                    block=1000,
                )
                for _, batch in incoming:
                    for entry_id, fields in batch:
                        await process(engine, redis, entry_id, fields)
        except (RedisError, SQLAlchemyError, OSError) as error:
            logger.warning("rule_consumer_retry reason=%s", type(error).__name__)
            await asyncio.sleep(1)
