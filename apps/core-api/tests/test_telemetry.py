from datetime import UTC, datetime, timedelta
from uuid import uuid4

from conftest import ADMIN, OTHER, bearer, login
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from test_devices import API, SERVICE, device, profile
from weconnect_contracts.telemetry import (
    DeviceConfiguration,
    IngressMeasurement,
    TelemetryMessage,
    telemetry_received,
)

from app.modules.audit import AuditLog
from app.modules.outbox import OutboxEvent
from app.modules.telemetry.models import ProcessedEvent
from app.modules.telemetry.service import store_measurements


def test_atomic_ingest_duplicate_history_and_owner_scope(app_client):
    client = bearer(login(app_client))
    other = bearer(login(app_client, OTHER))
    admin = bearer(login(app_client, ADMIN))
    registered = device(app_client, client, profile(app_client, client)).json()
    path = f"{API}/{registered['device']['id']}"
    resource = app_client.get(
        "/internal/v1/devices/" + registered["device"]["id"] + "/configuration", headers=SERVICE
    )
    transport = DeviceConfiguration.model_validate(resource.json())

    def message(values, measured_at=None):
        return TelemetryMessage(
            message_id=uuid4(), measured_at=measured_at or datetime.now(UTC), values=values
        )

    async def deliver(*messages):
        async with AsyncSession(app_client.app.state.test_engine) as db, db.begin():
            for body in messages:
                event = telemetry_received(body, transport)
                await store_measurements(
                    db, event, IngressMeasurement.model_validate(event.payload)
                )

    invalid = message({"test": 71, "unknown": False})
    app_client.portal.call(deliver, invalid, invalid)
    assert app_client.get(path + "/telemetry/latest", headers=client).json() == []
    assert app_client.get(path, headers=client).json()["status"] == "PENDING"

    sample = message({"test": 21.5})
    older = message({"test": 18.7}, datetime.now(UTC) - timedelta(days=1))
    app_client.portal.call(deliver, sample, older, sample)
    assert app_client.get(path, headers=client).json()["status"] == "ONLINE"
    page = app_client.get(path + "/telemetry", headers=client, params={"key": "test", "limit": 1})
    assert page.status_code == 200
    assert [row["value"] for row in page.json()["items"]] == [21.5]
    second = app_client.get(
        path + "/telemetry", headers=client, params={"cursor": page.json()["next_cursor"]}
    )
    assert [row["value"] for row in second.json()["items"]] == [18.7]
    latest = app_client.get(path + "/telemetry/latest", headers=client).json()
    assert [row["value"] for row in latest] == [21.5]
    assert app_client.get(path + "/telemetry/latest", headers=other).status_code == 404
    assert app_client.get(path + "/telemetry/latest", headers=admin).status_code == 403

    async def evidence():
        async with AsyncSession(app_client.app.state.test_engine) as db:
            outbox = (await db.scalars(select(OutboxEvent.event_type))).all()
            audit = (await db.scalars(select(AuditLog.action))).all()
            decisions = (await db.scalars(select(ProcessedEvent.result))).all()
            return outbox, audit, decisions

    outbox, audit, decisions = app_client.portal.call(evidence)
    assert outbox.count("telemetry.validated") == 2
    assert audit.count("telemetry.rejected") == 1
    assert sorted(decisions) == ["ACCEPTED", "ACCEPTED", "REJECTED"]


def test_broker_authorization_rejects_wrong_device_and_reused_credentials(app_client):
    client = bearer(login(app_client))
    registry = profile(app_client, client)
    registered = device(app_client, client, registry).json()
    alternate = device(app_client, client, registry).json()
    device_id = registered["device"]["id"]
    body = {
        "identifier": registered["credential"]["identifier"],
        "device_id": device_id,
        "protocol_id": "mqtt",
    }
    authorize = "/internal/v1/device-access/authorize"
    assert app_client.post(authorize, json=body).status_code == 401
    assert app_client.post(authorize, headers=SERVICE, json=body).status_code == 204
    assert (
        app_client.post(
            authorize, headers=SERVICE, json={**body, "device_id": alternate["device"]["id"]}
        ).status_code
        == 401
    )
    assert (
        app_client.post(f"{API}/{device_id}/credentials/rotate", headers=client).status_code == 200
    )
    assert app_client.post(authorize, headers=SERVICE, json=body).status_code == 401
