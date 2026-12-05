import asyncio
import json
from datetime import datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from weconnect_contracts.events import EventEnvelope

from app.streams import EventPublisher


@pytest.mark.parametrize(
    ("event_type", "stream"),
    [("telemetry.received", "iot.ingress"), ("command.acknowledged", "iot.acks")],
)
def test_publisher_routes_versioned_envelope(event_type: str, stream: str) -> None:
    redis = AsyncMock()
    envelope = EventEnvelope(
        event_id=uuid4(),
        event_type=event_type,
        timestamp=datetime.fromisoformat("2026-12-05T12:00:00+01:00"),
        correlation_id=uuid4(),
        device_id=uuid4(),
        payload={"value": 42},
    )

    asyncio.run(EventPublisher(redis).publish(envelope))

    redis.xadd.assert_awaited_once()
    name, fields = redis.xadd.await_args.args
    assert name == stream
    body = json.loads(fields["envelope"])
    assert body["schema_version"] == 1
    assert body["timestamp"] == "2026-12-05T11:00:00Z"
    assert body["correlation_id"] == str(envelope.correlation_id)


def test_publisher_rejects_core_owned_events() -> None:
    redis = AsyncMock()
    envelope = EventEnvelope(
        event_id=uuid4(),
        event_type="telemetry.validated",
        timestamp=datetime.fromisoformat("2026-12-05T11:00:00+00:00"),
        correlation_id=uuid4(),
        device_id=uuid4(),
        payload={},
    )
    with pytest.raises(ValueError, match="outside the gateway"):
        asyncio.run(EventPublisher(redis).publish(envelope))
    redis.xadd.assert_not_awaited()
