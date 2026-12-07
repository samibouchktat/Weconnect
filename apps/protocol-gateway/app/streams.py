from redis.asyncio import Redis
from redis.exceptions import RedisError
from weconnect_contracts.events import EventEnvelope
from weconnect_protocol_sdk import RegistryUnavailable

EVENT_STREAMS = {
    "telemetry.received": "iot.ingress",
    "device.status.changed": "iot.ingress",
    "command.dispatched": "iot.acks",
    "command.acknowledged": "iot.acks",
}


class EventPublisher:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def publish(self, event: EventEnvelope) -> None:
        stream = EVENT_STREAMS.get(event.event_type)
        if stream is None:
            raise ValueError("Event type is outside the gateway's publishing contract")
        try:
            fields = {"envelope": event.model_dump_json()}
            if stream == "iot.acks":
                await self._redis.xadd(
                    stream, fields, idmp=("weconnect-command-transport", event.event_id.bytes)
                )
            else:
                await self._redis.xadd(stream, fields)
        except RedisError:
            raise RegistryUnavailable from None
