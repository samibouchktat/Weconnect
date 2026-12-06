from datetime import UTC, datetime, timedelta
from uuid import UUID

from conftest import ADMIN, OTHER, bearer, login
from httpx2 import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from weconnect_contracts.device_registry import InstalledProtocol

from app.modules.audit import AuditLog
from app.modules.device_credentials.models import DeviceCredential
from app.modules.devices.models import Device
from app.modules.outbox import OutboxEvent
from app.modules.protocols.catalog import gateway_catalog_client

API = "/api/v1/devices"
VERIFY = "/internal/v1/device-access/verify"
SERVICE = {"Authorization": "Bearer service-test-token-with-at-least-32-bytes"}


def profile(client, token, visibility="PRIVATE") -> str:
    result = client.post(
        "/api/v1/device-profiles",
        headers=token,
        json={
            "name": "Mesure générique",
            "visibility": visibility,
            "telemetry": [{"key": "test", "label": "Mesure", "data_type": "NUMBER"}],
        },
    )
    assert result.status_code == 201, result.text
    return result.json()["id"]


def device(client, token, profile_id, **updates) -> Response:
    return client.post(
        API,
        headers=token,
        json={
            "name": "Capteur générique",
            "profile_id": profile_id,
            "protocol_id": "mqtt",
            **updates,
        },
    )


def verify(client, credential, protocol="mqtt", headers=SERVICE) -> Response:
    return client.post(
        VERIFY,
        headers=headers,
        json={
            "identifier": credential["identifier"],
            "secret": credential["secret"],
            "protocol_id": protocol,
        },
    )


def test_registration_scope_filters_and_initializer(app_client):
    owner = bearer(login(app_client))
    other = bearer(login(app_client, OTHER))
    admin = bearer(login(app_client, ADMIN))
    attempted = device(app_client, owner, profile(app_client, other))
    assert attempted.status_code == 404
    public_profile = profile(app_client, admin, "PUBLIC")
    created = device(app_client, owner, public_profile, location={"lat": 34, "lon": -6})
    assert created.status_code == 201, created.text
    assert created.headers["cache-control"] == "no-store"
    body = created.json()
    actual = body["device"]
    path = API + "/" + actual["id"]
    assert actual["status"] == "PENDING" and actual["last_seen_at"] is None
    assert actual["protocol_config"] == {"qos": 1, "keep_alive_seconds": 60}
    assert actual["location"] == {"lat": 34, "lon": -6}
    assert actual["profile_id"] == public_profile
    assert body["credential"]["secret"] and body["credential"]["usable"] is False
    assert body["credential"]["secret"] not in app_client.get(path, headers=owner).text

    listing = app_client.get(API, headers=owner, params={"status": "PENDING", "q": "capteur"})
    assert listing.json()["total"] == 1
    assert listing.json()["statuses"]["PENDING"] == 1
    assert app_client.get(API, headers=other).json()["items"] == []
    assert app_client.get(path, headers=other).status_code == 404
    assert app_client.patch(path, headers=other, json={"name": "Volé"}).status_code == 404
    assert app_client.delete(path, headers=other).status_code == 404
    assert app_client.post(path + "/credentials/rotate", headers=other).status_code == 404
    assert app_client.get(path, headers=admin).status_code == 403
    assert device(app_client, admin, public_profile).status_code == 403
    assert app_client.get("/api/v1/admin/devices", headers=owner).status_code == 403
    inventory = app_client.get("/api/v1/admin/devices", headers=admin).json()["items"]
    assert inventory[0]["id"] == actual["id"] and "location" not in inventory[0]
    assert "protocol_config" not in inventory[0]


def test_archived_and_disabled_choices_and_schema_validation(app_client):
    owner = bearer(login(app_client))
    admin = bearer(login(app_client, ADMIN))
    version = profile(app_client, owner)
    for protocol_config in (
        {"qos": True},
        {"qos": 2},
        {"keep_alive_seconds": 14},
        {"password": "cannot-be-stored"},
        {"qos": 1.5},
    ):
        response = device(app_client, owner, version, protocol_config=protocol_config)
        assert response.status_code == 422
        assert "cannot-be-stored" not in response.text
    assert (
        app_client.patch(
            "/api/v1/admin/protocols/mqtt/status", headers=admin, json={"enabled": False}
        ).status_code
        == 200
    )
    assert device(app_client, owner, version).status_code == 409
    assert (
        app_client.patch(
            "/api/v1/admin/protocols/mqtt/status", headers=admin, json={"enabled": True}
        ).status_code
        == 200
    )
    initial = device(app_client, owner, version).json()["device"]
    app_client.delete("/api/v1/device-profiles/" + version, headers=owner)
    assert device(app_client, owner, version).status_code == 404
    assert (
        app_client.patch(
            API + "/" + initial["id"],
            headers=owner,
            json={"name": "Historique"},
        ).status_code
        == 200
    )


def test_service_boundary_rotation_and_archive(app_client):
    owner = bearer(login(app_client))
    body = device(app_client, owner, profile(app_client, owner)).json()
    path = API + "/" + body["device"]["id"]
    old = body["credential"]
    assert verify(app_client, old, headers=owner).status_code == 401
    assert verify(app_client, old, headers={}).status_code == 401
    assert verify(app_client, old, protocol="http").status_code == 401
    assert verify(app_client, old).status_code == 200
    assert app_client.get(path, headers=owner).json()["last_seen_at"] is None
    rotated = app_client.post(path + "/credentials/rotate", headers=owner)
    assert rotated.headers["cache-control"] == "no-store"
    new = rotated.json()
    assert old["identifier"] != new["identifier"] and old["secret"] != new["secret"]
    assert verify(app_client, old).status_code == 401
    assert verify(app_client, new).status_code == 200
    assert app_client.patch(path, headers=owner, json={"protocol_id": "http"}).status_code == 200
    assert verify(app_client, new).status_code == 401
    newest = app_client.post(path + "/credentials/rotate", headers=owner).json()
    assert verify(app_client, newest, protocol="http").status_code == 200
    assert app_client.delete(path, headers=owner).status_code == 204
    assert app_client.delete(path, headers=owner).status_code == 204
    assert verify(app_client, newest, protocol="http").status_code == 401
    assert app_client.post(path + "/credentials/rotate", headers=owner).status_code == 409
    assert app_client.get(API, headers=owner).json()["total"] == 0
    assert (
        app_client.get(API, headers=owner, params={"include_archived": True}).json()["total"] == 1
    )

    async def stored():
        async with AsyncSession(app_client.app.state.test_engine) as session:
            events = (await session.scalars(select(OutboxEvent))).all()
            credentials = (await session.scalars(select(DeviceCredential))).all()
            audits = (await session.scalars(select(AuditLog))).all()
            return events, credentials, audits

    events, credentials, audits = app_client.portal.call(stored)
    assert len(events) == 5
    assert [row.event_type for row in events].count("device.archived") == 1
    assert all(row.published_at is None for row in events)
    assert all(row.revoked_at is not None for row in credentials)
    assert all(len(row.secret_hash) == 64 for row in credentials)
    secrets = [old["secret"], new["secret"], newest["secret"]]
    assert all(secret not in str(row.payload) for row in events for secret in secrets)
    assert {row.correlation_id for row in events} <= {row.correlation_id for row in audits}
    assert "auth.login" in {row.action for row in audits}


def test_status_uses_authenticated_observation_and_timeout(app_client):
    owner = bearer(login(app_client))
    record = device(app_client, owner, profile(app_client, owner)).json()
    path = API + "/" + record["device"]["id"]

    async def observe(seconds_ago):
        async with AsyncSession(app_client.app.state.test_engine) as session, session.begin():
            item = await session.get(Device, UUID(record["device"]["id"]))
            item.record_authenticated_activity(datetime.now(UTC) - timedelta(seconds=seconds_ago))

    app_client.portal.call(observe, 100)
    assert app_client.get(path, headers=owner).json()["status"] == "OFFLINE"
    assert app_client.get(API, headers=owner, params={"status": "OFFLINE"}).json()["total"] == 1
    app_client.portal.call(observe, 5)
    assert app_client.get(path, headers=owner).json()["status"] == "ONLINE"
    assert (
        app_client.patch(path, headers=owner, json={"enabled": False}).json()["status"]
        == "DISABLED"
    )
    assert verify(app_client, record["credential"]).status_code == 401
    assert (
        app_client.patch(path, headers=owner, json={"enabled": True}).json()["status"] == "PENDING"
    )


def test_gateway_catalog_installed_and_public_availability(app_client):
    admin = bearer(login(app_client, ADMIN))
    planned = app_client.get("/api/v1/protocols/mqtt", headers=admin).json()
    assert planned["installed"] is False and planned["available"] is False
    adapter = InstalledProtocol(
        protocol_id="coap",
        name="CoAP Test",
        version="0.1.0",
        configuration_schema={"type": "object", "additionalProperties": False},
        capabilities=["telemetry"],
        available=True,
    )

    async def installed():
        return {"coap": adapter}

    app_client.app.dependency_overrides[gateway_catalog_client] = lambda: installed
    synchronized = app_client.post("/api/v1/admin/protocols/synchronize", headers=admin)
    assert synchronized.status_code == 200, synchronized.text
    protocol = next(row for row in synchronized.json() if row["id"] == "coap")
    assert protocol["installed"] is True and protocol["available"] is True
    assert protocol["enabled"] is False
    assert app_client.post("/api/v1/admin/protocols/synchronize", headers=admin).status_code == 200


def test_suspension_blocks_device_credential_and_client_session(app_client):
    owner = bearer(login(app_client))
    admin = bearer(login(app_client, ADMIN))
    body = device(app_client, owner, profile(app_client, owner)).json()
    user_id = body["device"]["owner_id"]
    assert verify(app_client, body["credential"]).status_code == 200
    response = app_client.patch(
        f"/api/v1/users/{user_id}", headers=admin, json={"status": "SUSPENDED"}
    )
    assert response.status_code == 200
    assert app_client.get(API, headers=owner).status_code == 401
    assert verify(app_client, body["credential"]).status_code == 401
    configuration = f"/internal/v1/devices/{body['device']['id']}/configuration"
    assert app_client.get(configuration, headers=SERVICE).status_code == 404
    assert app_client.get(configuration, headers=owner).status_code == 401
