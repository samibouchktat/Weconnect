from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from weconnect_contracts.telemetry import DeviceConfiguration
from weconnect_http import HttpAdapter
from weconnect_protocol_sdk import GatewayContext


def test_http_normalizes_device_from_registry_and_bounds_payload():
    app = FastAPI()
    adapter = HttpAdapter()
    device = DeviceConfiguration(
        device_id=uuid4(),
        profile_id=uuid4(),
        protocol_id="http",
        protocol_config={},
        connection_timeout=60,
    )
    publish = AsyncMock()
    verify = AsyncMock(return_value=device)
    data = {
        "message_id": str(uuid4()),
        "measured_at": datetime.now(UTC).isoformat(),
        "values": {"pressure": 18},
    }
    headers = {"X-Device-Id": "fixture", "Authorization": "Bearer fixture"}
    with TestClient(app) as client:
        client.portal.call(
            adapter.start,
            GatewayContext(publish=publish, verify_device=verify, mount_http=app.include_router),
        )
        url = "/iot/v1/telemetry"
        assert client.post(url, json=data).status_code == 401
        valid = client.post(url, headers=headers, json=data)
        assert valid.status_code == 202
        verify.assert_awaited_with("fixture", "fixture", "http")
        envelope = publish.await_args.args[0]
        assert envelope.device_id == device.device_id
        assert envelope.payload["values"] == data["values"]
        assert (
            client.post(url, headers=headers, json={**data, "device_id": str(uuid4())}).status_code
            == 422
        )
        assert (
            client.post(
                url, headers=headers, json={**data, "values": {"a": "x" * 33000}}
            ).status_code
            == 413
        )
        publish.assert_awaited_once()
