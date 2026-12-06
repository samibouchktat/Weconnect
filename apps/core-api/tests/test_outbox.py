from datetime import UTC, datetime, timedelta
from uuid import uuid4

from redis.exceptions import ConnectionError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.device_registry import DeviceChange, DeviceReference

from app.modules.outbox import OutboxEvent, enqueue
from app.workers.outbox import relay_one


def test_outbox_retry_reuses_deduplication_key(app_client):
    engine = app_client.app.state.test_engine
    event = DeviceChange(
        event_id=uuid4(),
        correlation_id=uuid4(),
        timestamp=datetime.now(UTC),
        event_type="device.created",
        payload=DeviceReference(device_id=uuid4(), protocol_id="mqtt"),
    )
    written = {}

    class Broker:
        async def xadd(self, stream, fields, idmp):
            assert stream == "core.events"
            assert idmp == ("weconnect-device-registry", event.event_id.bytes)
            first = idmp not in written
            written.setdefault(idmp, fields)
            if first:
                raise ConnectionError("confirmation lost")
            return b"1-0"

    async def scenario():
        redis = Broker()
        async with AsyncSession(engine) as session, session.begin():
            enqueue(session, event)
        assert await relay_one(engine, redis) is True
        assert await relay_one(engine, redis) is False
        async with AsyncSession(engine) as session, session.begin():
            await session.execute(
                update(OutboxEvent).values(next_attempt_at=datetime.now(UTC) - timedelta(seconds=1))
            )
        assert await relay_one(engine, redis) is True
        assert await relay_one(engine, redis) is False
        async with AsyncSession(engine) as session:
            row = await session.scalar(select(OutboxEvent))
            assert row.attempts == 2 and row.published_at is not None
        assert len(written) == 1

    app_client.portal.call(scenario)
