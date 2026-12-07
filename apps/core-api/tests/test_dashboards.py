from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID, uuid4

from conftest import ADMIN, OTHER, bearer, login
from sqlalchemy.ext.asyncio import AsyncSession
from test_devices import device
from weconnect_contracts.telemetry import (
    DeviceConfiguration,
    IngressMeasurement,
    TelemetryMessage,
    telemetry_received,
)

from app.modules.telemetry.service import store_measurements

ROOT = "/api/v1/dashboards"


def source(client, headers, name):
    profile = client.post(
        "/api/v1/device-profiles",
        headers=headers,
        json={
            "name": name,
            "visibility": "PRIVATE",
            "telemetry": [
                {"key": "temp", "label": "Température", "unit": "°C", "data_type": "NUMBER"},
                {"key": "state", "label": "Marche mesurée", "data_type": "BOOLEAN"},
                {"key": "gps", "label": "GPS", "data_type": "LOCATION"},
            ],
            "commands": [
                {
                    "key": "set_power",
                    "label": "Marche",
                    "parameters": [{"key": "enabled", "label": "Marche", "data_type": "BOOLEAN"}],
                }
            ],
        },
    )
    assert profile.status_code == 201
    revision = profile.json()
    registered = device(client, headers, revision["id"], name=name).json()["device"]
    return registered, revision


def binding(device, definition=None, kind="TELEMETRY", control=None):
    return {
        "device_id": device["id"],
        "definition_id": definition,
        "kind": kind,
        "parameter_key": control,
    }


def widget(kind, bindings, x=0, y=0, minimum=None, maximum=None):
    return {
        "id": str(uuid4()),
        "kind": kind,
        "title": kind,
        "layout": {"x": x, "y": y, "width": 4, "height": 3},
        "options": {"minimum": minimum, "maximum": maximum},
        "bindings": bindings,
    }


def test_layout_revision_roles_and_archived_source(app_client):
    owner = bearer(login(app_client))
    other = bearer(login(app_client, OTHER))
    admin = bearer(login(app_client, ADMIN))
    owned, revision = source(app_client, owner, "Serre privée")
    foreign, foreign_profile = source(app_client, other, "Capteur tiers")
    temperature = next(row["id"] for row in revision["telemetry"] if row["key"] == "temp")
    track = next(row["id"] for row in revision["telemetry"] if row["key"] == "gps")
    from_other = foreign_profile["telemetry"][0]["id"]
    first = widget("GAUGE", [binding(owned, temperature)], minimum=0, maximum=50)
    second = widget("MAP", [binding(owned, track)], x=4)
    body = {"name": "Surveillance", "description": "Mesures locales", "widgets": [first, second]}

    assert app_client.post(ROOT, headers=admin, json=body).status_code == 403
    assert (
        app_client.post(
            ROOT,
            headers=owner,
            json={
                **body,
                "widgets": [widget("KPI", [binding(foreign, from_other)])],
            },
        ).status_code
        == 404
    )
    assert (
        app_client.post(
            ROOT,
            headers=owner,
            json={
                **body,
                "widgets": [widget("MAP", [binding(owned, temperature)])],
            },
        ).status_code
        == 422
    )
    assert (
        app_client.post(
            ROOT,
            headers=owner,
            json={
                **body,
                "widgets": [first, {**second, "layout": first["layout"]}],
            },
        ).status_code
        == 422
    )
    created = app_client.post(ROOT, headers=owner, json=body)
    assert created.status_code == 201, created.text
    current = created.json()
    path = f"{ROOT}/{current['id']}"

    assert app_client.get(path, headers=other).status_code == 404
    assert app_client.get(path + "/data", headers=other).status_code == 404
    assert (
        app_client.post(
            "/api/v1/ws-ticket", headers=other, json={"dashboard_id": current["id"]}
        ).status_code
        == 404
    )
    assert app_client.get(ROOT, headers=other).json() == []
    assert app_client.get("/api/v1/admin/dashboards", headers=owner).status_code == 403
    assert app_client.get("/api/v1/admin/dashboards", headers=admin).json() == {
        "dashboards": 1,
        "widgets": 2,
        "owners": 1,
    }
    sources = app_client.get(ROOT + "/sources", headers=owner).json()
    assert [row["id"] for row in sources] == [owned["id"]]

    update = deepcopy(body)
    update["revision"] = 1
    update["widgets"][1]["layout"].update(x=6, width=6, height=4)
    saved = app_client.put(path, headers=owner, json=update)
    assert saved.status_code == 200, saved.text
    assert app_client.put(path, headers=owner, json=update).status_code == 409
    board = app_client.get(path, headers=owner).json()
    assert board["revision"] == 2 and board["widgets"][1]["layout"]["width"] == 6
    assert app_client.delete(f"/api/v1/devices/{owned['id']}", headers=owner).status_code == 204
    assert all(
        not item["bindings"][0]["available"]
        for item in app_client.get(path + "/data", headers=owner).json()
    )
    update["revision"] = 2
    assert app_client.put(path, headers=owner, json=update).status_code == 200
    assert app_client.delete(path, headers=other).status_code == 404
    assert app_client.delete(path, headers=owner).status_code == 204
    assert app_client.get(path, headers=owner).status_code == 404


def test_sources_use_real_values_and_widget_uses_command_service(app_client):
    owner = bearer(login(app_client))
    registered, profile = source(app_client, owner, "Pompe locale")
    ids = {row["key"]: row["id"] for row in profile["telemetry"]}
    widgets = [
        widget("LINE", [binding(registered, ids["temp"])], x=4),
        widget(
            "SWITCH",
            [
                binding(registered, profile["commands"][0]["id"], "COMMAND", "enabled"),
                binding(registered, ids["state"]),
            ],
        ),
    ]
    board = app_client.post(ROOT, headers=owner, json={"name": "Pompe", "widgets": widgets})
    assert board.status_code == 201, board.text
    path = f"{ROOT}/{board.json()['id']}"

    async def ingest():
        data = DeviceConfiguration(
            device_id=UUID(registered["id"]),
            profile_id=UUID(profile["id"]),
            protocol_id="mqtt",
            protocol_config={},
            connection_timeout=60,
        )
        sample = TelemetryMessage(
            message_id=uuid4(), measured_at=datetime.now(UTC), values={"temp": 22.5, "state": False}
        )
        envelope = telemetry_received(sample, data)
        async with AsyncSession(app_client.app.state.test_engine) as db, db.begin():
            await store_measurements(
                db, envelope, IngressMeasurement.model_validate(envelope.payload)
            )

    app_client.portal.call(ingest)
    readings = app_client.get(path + "/data", headers=owner).json()
    keyed = {item["id"]: item["bindings"] for item in readings}
    assert keyed[widgets[0]["id"]][0]["points"][0]["value"] == 22.5
    assert keyed[widgets[1]["id"]][1]["points"][0]["value"] is False
    post = f"{path}/widgets/{widgets[1]['id']}/command"
    action = {"value": True, "request_id": str(uuid4()), "revision": board.json()["revision"]}
    assert app_client.post(post, headers=owner, json={**action, "revision": 2}).status_code == 409
    assert app_client.post(post, headers=owner, json={**action, "value": 1}).status_code == 422
    accepted = app_client.post(post, headers=owner, json=action)
    assert accepted.status_code == 202, accepted.text
    assert accepted.json()["parameters"] == {"enabled": True}
    assert app_client.post(post, headers=owner, json=action).json()["id"] == accepted.json()["id"]
    assert (
        app_client.get(path + "/data", headers=owner).json()[0]["bindings"][0]["command_status"]
        == "PENDING"
    )
