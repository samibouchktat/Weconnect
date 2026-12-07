from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from conftest import ADMIN, OTHER, bearer, login
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from test_devices import API, SERVICE, device
from weconnect_contracts.commands import CommandDeliveryResult, transport_event

from app.modules.audit import AuditLog
from app.modules.commands.models import Command
from app.modules.commands.service import apply_transport_result, expire_due


def actuator(app_client, owner):
    draft = {
        "name": "Pompe de recette",
        "visibility": "PRIVATE",
        "commands": [
            {
                "key": "set_power",
                "label": "Régler la pompe",
                "parameters": [
                    {"key": "enabled", "label": "Marche", "data_type": "BOOLEAN"},
                    {
                        "key": "power",
                        "label": "Puissance",
                        "data_type": "INTEGER",
                        "required": False,
                        "constraints": {"minimum": 0, "maximum": 100},
                    },
                ],
            }
        ],
    }
    result = app_client.post("/api/v1/device-profiles", headers=owner, json=draft)
    assert result.status_code == 201
    return device(app_client, owner, result.json()["id"]).json()["device"]["id"]


def test_command_validation_scope_and_idempotency(app_client):
    owner = bearer(login(app_client))
    other = bearer(login(app_client, OTHER))
    admin = bearer(login(app_client, ADMIN))
    device_id = actuator(app_client, owner)
    path = f"{API}/{device_id}/commands"
    draft = {
        "command_key": "set_power",
        "parameters": {"enabled": False, "power": 55},
        "request_id": str(uuid4()),
    }
    for params in ({}, {"enabled": 0}, {"enabled": True, "power": 101}, {"enabled": True, "x": 0}):
        assert (
            app_client.post(path, headers=owner, json={**draft, "parameters": params}).status_code
            == 422
        )
    assert app_client.post(path, headers=admin, json=draft).status_code == 403
    assert app_client.post(path, headers=other, json=draft).status_code == 404
    first = app_client.post(path, headers=owner, json=draft)
    assert first.status_code == 202, first.text
    found = first.json()
    assert found["status"] == "PENDING"
    assert app_client.post(path, headers=owner, json=draft).json()["id"] == found["id"]
    draft["parameters"]["enabled"] = True
    assert app_client.post(path, headers=owner, json=draft).status_code == 409
    listing = app_client.get(path, headers=owner).json()
    assert len(listing) == 1 and listing[0]["id"] == found["id"]
    resource = "/api/v1/commands/" + found["id"]
    assert app_client.get(resource, headers=other).status_code == 404
    assert app_client.get(resource, headers=admin).status_code == 403

    internal = "/internal/v1/commands/" + found["id"]
    assert app_client.get(internal + "/delivery", headers=owner).status_code == 401
    assert app_client.get(internal + "/delivery", headers=SERVICE).status_code == 200
    assert app_client.get(internal + f"/devices/{uuid4()}", headers=SERVICE).status_code == 404
    assert app_client.delete(f"{API}/{device_id}", headers=owner).status_code == 204
    assert app_client.get(internal + "/delivery", headers=SERVICE).status_code == 404
    assert app_client.get(resource, headers=owner).status_code == 200


def test_transport_ack_duplicate_and_expiration(app_client):
    owner = bearer(login(app_client))
    device_id = UUID(actuator(app_client, owner))
    path = f"{API}/{device_id}/commands"
    params = {"command_key": "set_power", "parameters": {"enabled": True}}
    first = UUID(app_client.post(path, headers=owner, json=params).json()["id"])
    second = UUID(app_client.post(path, headers=owner, json=params).json()["id"])
    engine = app_client.app.state.test_engine

    async def report(event):
        result = CommandDeliveryResult.model_validate(event.payload)
        async with AsyncSession(engine) as db, db.begin():
            await apply_transport_result(db, event, result)

    def view(command_id):
        return app_client.get(f"/api/v1/commands/{command_id}", headers=owner).json()

    app_client.portal.call(report, transport_event(uuid4(), first, success=True))
    assert view(first)["status"] == "PENDING"
    app_client.portal.call(report, transport_event(device_id, first))
    assert view(first)["status"] == "DISPATCHED"
    ack = transport_event(device_id, first, success=True)
    app_client.portal.call(report, ack)
    app_client.portal.call(report, ack)
    app_client.portal.call(report, transport_event(device_id, first, success=False))
    assert view(first)["status"] == "SUCCEEDED"

    async def expire():
        async with AsyncSession(engine) as db, db.begin():
            command = await db.get(Command, second)
            command.expires_at = datetime.now(UTC) - timedelta(seconds=2)
            await db.flush()
            await expire_due(db)

    app_client.portal.call(expire)
    app_client.portal.call(report, transport_event(device_id, second, success=True))
    assert view(second)["status"] == "EXPIRED"

    async def audit():
        async with AsyncSession(engine) as db:
            return (await db.scalars(select(AuditLog.action))).all()

    actions = app_client.portal.call(audit)
    assert actions.count("command.succeeded") == 1
    assert actions.count("command.late_ack") == 1
    assert actions.count("command.foreign_result") == 1
