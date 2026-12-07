import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError
from weconnect_contracts.commands import CommandRequested
from weconnect_contracts.events import CommandEnvelope
from weconnect_protocol_sdk import RegistryUnavailable

from app.core_registry import CoreRegistry
from app.registry import ProtocolRegistry

logger = logging.getLogger(__name__)
STREAM = "iot.commands"
GROUP = "gateway-commands"


class CommandQueue:
    """Redis-backed polling index. The Core owns the command content and validity."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    def key(self, device_id: UUID) -> str:
        return f"device:pending-commands:{device_id}"

    async def put(self, command: CommandEnvelope) -> None:
        key = self.key(command.device_id)
        try:
            async with self.redis.pipeline(transaction=True) as pipe:
                pipe.zadd(key, {str(command.command_id): command.expires_at.timestamp()})
                pipe.expire(key, 310)
                await pipe.execute()
        except RedisError:
            raise RegistryUnavailable from None

    async def pending(self, device_id: UUID) -> list[UUID]:
        key = self.key(device_id)
        try:
            async with self.redis.pipeline(transaction=True) as pipe:
                pipe.zremrangebyscore(key, "-inf", datetime.now(UTC).timestamp())
                pipe.zrange(key, 0, 9)
                _, ids = await pipe.execute()
        except RedisError:
            raise RegistryUnavailable from None
        return [UUID(item.decode()) for item in ids]

    async def remove(self, device_id: UUID, command_id: UUID) -> None:
        try:
            await self.redis.zrem(self.key(device_id), str(command_id))
        except RedisError:
            raise RegistryUnavailable from None


async def process(
    redis: Redis, registry: ProtocolRegistry, core: CoreRegistry, entry_id, fields
) -> None:
    try:
        request = CommandRequested.model_validate_json(fields[b"envelope"])
    except (ValidationError, KeyError):
        async with redis.pipeline(transaction=True) as pipe:
            pipe.xadd("iot.commands.dead", {"source_id": entry_id, "reason": "invalid_request"})
            pipe.xack(STREAM, GROUP, entry_id)
            await pipe.execute()
        return

    if request.payload.expires_at > datetime.now(UTC):
        try:
            current = await core.delivery(request.payload.command_id)
            if current is not None:
                adapter = registry.adapter(current.protocol_id)
                if adapter is None or "commands" not in adapter.capabilities:
                    raise RegistryUnavailable
                await adapter.dispatch_command(current)
        except (RegistryUnavailable, TimeoutError):
            return
    await redis.xack(STREAM, GROUP, entry_id)


async def consume(redis: Redis, registry: ProtocolRegistry, core: CoreRegistry) -> None:
    consumer = uuid4().hex
    cursor = "0-0"
    while True:
        try:
            try:
                await redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
            except ResponseError as error:
                if not str(error).startswith("BUSYGROUP"):
                    raise
            cursor, pending, _ = await redis.xautoclaim(
                STREAM, GROUP, consumer, min_idle_time=2500, start_id=cursor, count=8
            )
            for entry_id, fields in pending:
                await process(redis, registry, core, entry_id, fields)
            incoming = await redis.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=8, block=700)
            for _, batch in incoming:
                for entry_id, fields in batch:
                    await process(redis, registry, core, entry_id, fields)
        except (RedisError, OSError) as error:
            logger.warning("gateway_command_stream_retry reason=%s", type(error).__name__)
            await asyncio.sleep(1)
