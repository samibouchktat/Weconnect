from uuid import uuid4

import pytest
from conftest import ADMIN, CLIENT, OTHER, bearer, login

CATALOG = "/api/v1/device-profiles"


def payload(visibility="PRIVATE"):
    return {
        "name": "Modèle d’équipement",
        "visibility": visibility,
        "telemetry": [
            {
                "key": "signal",
                "label": "Signal",
                "data_type": "NUMBER",
                "unit": "%",
                "constraints": {"minimum": 0, "maximum": 100},
            }
        ],
        "commands": [
            {
                "key": "update",
                "label": "Mettre à jour",
                "parameters": [
                    {"key": "enabled", "label": "Activer", "data_type": "BOOLEAN"},
                    {
                        "key": "position",
                        "label": "Position",
                        "data_type": "LOCATION",
                        "required": False,
                    },
                ],
            }
        ],
    }


def create(client, credentials, *, visibility="PRIVATE"):
    response = client.post(CATALOG, headers=credentials, json=payload(visibility))
    assert response.status_code == 201, response.text
    return response.json()


def test_reads_and_edits_enforce_visibility_without_leaking_private_ids(app_client):
    owner = bearer(login(app_client, CLIENT))
    outsider = bearer(login(app_client, OTHER))
    admin = bearer(login(app_client, ADMIN))
    private = create(app_client, owner)
    public = create(app_client, admin, visibility="PUBLIC")
    private_path = f"{CATALOG}/{private['id']}"
    public_path = f"{CATALOG}/{public['id']}"
    assert app_client.get(private_path, headers=owner).status_code == 200
    for actor in (outsider, admin):
        assert app_client.get(private_path, headers=actor).status_code == 404
        assert (
            app_client.patch(private_path, headers=actor, json={"name": "Altéré"}).status_code
            == 404
        )
        assert app_client.delete(private_path, headers=actor).status_code == 404
        assert (
            app_client.post(
                f"{private_path}/versions",
                headers=actor,
                json={"name": "Altéré", "telemetry": payload()["telemetry"]},
            ).status_code
            == 404
        )
        assert {row["id"] for row in app_client.get(CATALOG, headers=actor).json()} == {
            public["id"]
        }
    assert app_client.get(public_path, headers=outsider).status_code == 200
    assert (
        app_client.patch(public_path, headers=outsider, json={"name": "Altéré"}).status_code == 404
    )
    assert app_client.post(CATALOG, headers=outsider, json=payload("PUBLIC")).status_code == 403
    assert app_client.post(CATALOG, headers=admin, json=payload()).status_code == 403


def test_new_version_keeps_definitions_and_archives_without_erasing(app_client):
    headers = bearer(login(app_client))
    record = create(app_client, headers)
    path = f"{CATALOG}/{record['id']}"
    assert record["id"] == record["family_id"] and record["version"] == 1
    assert (
        app_client.patch(path, headers=headers, json={"name": "Modèle révisé"}).json()["name"]
        == "Modèle révisé"
    )
    revision = payload()
    revision.pop("visibility")
    revision["telemetry"][0]["constraints"]["maximum"] = 50
    new = app_client.post(f"{path}/versions", headers=headers, json=revision)
    assert new.status_code == 201, new.text
    latest = new.json()
    assert latest["version"] == 2
    assert latest["family_id"] == record["family_id"]
    assert latest["telemetry"][0]["id"] != record["telemetry"][0]["id"]
    assert (
        app_client.get(path, headers=headers).json()["telemetry"][0]["constraints"]["maximum"]
        == 100
    )
    assert app_client.post(f"{path}/versions", headers=headers, json=revision).status_code == 409
    assert app_client.delete(path, headers=headers).status_code == 204
    assert app_client.delete(path, headers=headers).status_code == 204
    assert app_client.get(path, headers=headers).json()["archived_at"] is not None
    assert [row["id"] for row in app_client.get(CATALOG, headers=headers).json()] == [latest["id"]]
    assert len(app_client.get(f"{CATALOG}?include_archived=true", headers=headers).json()) == 2
    schema = latest["commands"][0]["parameter_schema"]
    assert schema["required"] == ["enabled"]
    assert schema["properties"]["position"]["properties"]["lat"]["maximum"] == 90


@pytest.mark.parametrize("variant", ["duplicate", "inverted", "invalid_type", "nested_id", "empty"])
def test_invalid_capabilities_are_rejected(app_client, variant):
    headers = bearer(login(app_client))
    body = payload()
    match variant:
        case "duplicate":
            body["telemetry"].append(body["telemetry"][0].copy())
        case "inverted":
            body["telemetry"][0]["constraints"] = {"minimum": 60, "maximum": 10}
        case "invalid_type":
            body["telemetry"][0]["data_type"] = "BOOLEAN"
        case "nested_id":
            body["telemetry"][0]["id"] = str(uuid4())
        case "empty":
            body.update(telemetry=[], commands=[])
    assert app_client.post(CATALOG, headers=headers, json=body).status_code == 422


def test_command_only_and_telemetry_only_profiles_are_supported(app_client):
    headers = bearer(login(app_client))
    for omitted in ("commands", "telemetry"):
        body = payload()
        body.pop(omitted)
        assert app_client.post(CATALOG, headers=headers, json=body).status_code == 201
