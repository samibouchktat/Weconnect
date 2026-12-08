"""Real agriculture, home and tracking flows on a disposable WEConnect stack."""

import json
import os
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from uuid import UUID, uuid4

from websockets.sync.client import connect

shared = runpy.run_path(str(Path(__file__).with_name("Test-Telemetry.py")))
from receive_commands import HttpCommands, SimulatedActuator  # noqa: E402
from run_scenario import poll_actuator  # noqa: E402
from scenarios import SCENARIOS  # noqa: E402

api, login, wait_for = (shared[name] for name in ("api", "login", "wait_for"))
BASE, MQTT_PORT, MqttSender, message, send_http, expect_event = (
    shared[name]
    for name in ("BASE", "MQTT_PORT", "MqttSender", "message", "send_http", "expect_event")
)


def occurrences(catalog, protocol):
    return next((row for row in catalog if row["id"] == protocol), None)


def history(rule, owner):
    return api(f"/rules/{rule['id']}/executions", 200, token=owner)


def run():
    admin = login(os.environ["WE_CONNECT_RECIPE_ADMIN"], os.environ["WE_CONNECT_RECIPE_PASSWORD"])
    mail = os.environ["WE_CONNECT_RECIPE_MAILPIT_URL"]
    marker = uuid4().hex[:10]
    email = f"demo-{marker}@example.org"
    password = uuid4().hex
    for address in (email, f"visitor-{marker}@example.org"):
        api(
            "/users",
            201,
            method="POST",
            token=admin,
            body={
                "email": address,
                "password": password,
                "first_name": "Recette",
                "last_name": "Intégration",
                "email_verified": True,
            },
        )
    owner = login(email, password)
    visitor = login(f"visitor-{marker}@example.org", password)
    api("/admin/audit", 403, token=owner)
    api("/admin/notifications", 403, token=owner)
    catalog = api("/admin/protocols/synchronize", 200, method="POST", token=admin, body={})
    probe = occurrences(catalog, "integration_probe")
    if os.getenv("WE_CONNECT_RECIPE_EXPECT_PROBE") == "1":
        assert probe and probe["installed"] and probe["available"] and not probe["enabled"]
        assert probe["capabilities"] == []
        assert probe["configuration_schema"]["required"] == ["station"]
        assert probe["configuration_supported"]
        assert occurrences(api("/protocols", 200, token=owner), "integration_probe") == probe
        print("Plugin tiers découvert, schéma exposé, désactivé par défaut.")
    else:
        assert probe is None or not probe["installed"]

    profiles = {
        name: api("/device-profiles", 201, method="POST", token=owner, body=scenario.profile)
        for name, scenario in SCENARIOS.items()
    }
    devices = {
        name: api(
            "/devices",
            201,
            method="POST",
            token=owner,
            body={
                "name": f"Recette {name} {marker}",
                "profile_id": profiles[name]["id"],
                "protocol_id": scenario.protocol,
            },
        )
        for name, scenario in SCENARIOS.items()
    }
    source = devices["agriculture"]["device"]["id"]
    house = devices["maison"]["device"]["id"]
    car = devices["tracking"]["device"]["id"]
    humidity = next(
        row for row in profiles["agriculture"]["telemetry"] if row["key"] == "humidite_sol"
    )
    position = next(row for row in profiles["tracking"]["telemetry"] if row["key"] == "position")
    command = profiles["maison"]["commands"][0]
    title = f"Humidité basse {marker}"
    rule = api(
        "/rules",
        201,
        method="POST",
        token=owner,
        body={
            "name": title,
            "device_id": source,
            "trigger_definition_id": humidity["id"],
            "cooldown_seconds": 0,
            "conditions": [{"definition_id": humidity["id"], "operator": "LT", "value": 30}],
            "actions": [
                {
                    "kind": "COMMAND",
                    "device_id": house,
                    "definition_id": command["id"],
                    "parameters": {"enabled": True},
                },
                {"kind": "IN_APP", "title": title, "message": "Humidité simulée sous 30 %."},
                {"kind": "EMAIL", "title": title, "message": "Humidité simulée sous 30 %."},
            ],
        },
    )
    path = f"/rules/{rule['id']}"
    greenhouse = SCENARIOS["agriculture"]
    house_scenario = SCENARIOS["maison"]
    car_scenario = SCENARIOS["tracking"]
    sample = greenhouse.sample(3, False)
    assert sample["humidite_sol"] == 18
    dry = api(path + "/dry-run", 200, method="POST", token=owner, body={"values": sample})
    assert dry["decision"] == "TRIGGERED" and len(dry["actions"]) == 3
    assert not history(rule, owner)
    assert api("/notifications", 200, token=owner)["unread"] == 0
    api(path, 200, method="PATCH", token=owner, body={"revision": 1, "enabled": True})
    api(path + "/executions", 404, token=visitor)

    def mqtt(name):
        credential = devices[name]["credential"]
        return MqttSender("127.0.0.1", MQTT_PORT, credential["identifier"], credential["secret"])

    def publish(sender, device, payload):
        reason = sender.publish(UUID(device), payload)
        assert not reason.is_failure and reason.value != 16

    def measurements(device):
        return {
            row["key"]: row["value"]
            for row in api(f"/devices/{device}/telemetry/latest", 200, token=owner)
        }

    def smtp_received():
        with urlopen(mail + "/api/v1/messages", timeout=4) as response:
            return next(
                (row for row in json.load(response)["messages"] if row["Subject"] == title), None
            )

    house_access = devices["maison"]["credential"]
    receiver = HttpCommands(BASE, house_access["identifier"], house_access["secret"])
    assert receiver.poll() == []
    ticket = api("/ws-ticket", 201, method="POST", token=owner, body={"notifications": True})[
        "ticket"
    ]
    with (
        TemporaryDirectory() as work,
        connect(BASE.replace("http://", "ws://", 1) + "/ws", origin=BASE, open_timeout=8) as live,
        mqtt("agriculture") as sensor,
        mqtt("tracking") as tracker,
    ):
        live.send(ticket)
        expect_event(live, "subscribed")
        packet = message(sample)
        publish(sensor, source, packet)
        expect_event(live, "notification.created")
        request = wait_for(receiver.poll, "Automated command not delivered")[0]
        assert request.command_key == "set_power" and request.parameters == {"enabled": True}
        actuator = SimulatedActuator(Path(work) / "prise.db")
        try:
            poll_actuator(receiver, actuator, UUID(house))
            assert actuator.enabled()
            measured = house_scenario.sample(0, actuator.enabled())
            assert (
                send_http(
                    BASE, house_access["identifier"], house_access["secret"], message(measured)
                )
                == 202
            )
        finally:
            actuator.close()
        wait_for(lambda: measurements(house).get("etat_prise") is True, "No house feedback")
        mail_record = wait_for(smtp_received, "Mailpit did not receive the rule notification")
        assert email in {entry["Address"] for entry in mail_record["To"]}
        alert = api("/notifications", 200, token=owner)
        assert alert["unread"] == 1 and alert["items"][0]["title"] == title
        assert not api("/notifications", 200, token=visitor)["items"]
        api(
            f"/notifications/{alert['items'][0]['id']}",
            200,
            method="PATCH",
            token=owner,
            body={"read": True},
        )

        def settled():
            rows = history(rule, owner)
            return rows and [row["status"] for row in rows[0]["actions"]] == [
                "SUCCEEDED",
                "ACCEPTED",
                "ACCEPTED",
            ]

        wait_for(settled, "Command and notification results not consolidated")
        publish(sensor, source, packet)
        repeated = greenhouse.sample(5, False)
        publish(sensor, source, message(repeated))
        wait_for(
            lambda: measurements(source).get("humidite_sol") == repeated["humidite_sol"],
            "Repeated true sample not stored",
        )
        assert len(history(rule, owner)) == 1
        publish(tracker, car, message(car_scenario.sample(0, False)))
        wait_for(lambda: measurements(car).get("contact") is False, "No first GPS point")
        publish(tracker, car, message(car_scenario.sample(4, False)))
        gps = car_scenario.sample(4, False)["position"]
        wait_for(lambda: measurements(car).get("position") == gps, "No second GPS point")

    map_id = str(uuid4())
    board = api(
        "/dashboards",
        201,
        method="POST",
        token=owner,
        body={
            "name": f"Tracking {marker}",
            "widgets": [
                {
                    "id": map_id,
                    "kind": "MAP",
                    "title": "Carte de recette",
                    "layout": {"x": 0, "y": 0, "width": 5, "height": 4},
                    "bindings": [
                        {"kind": "TELEMETRY", "device_id": car, "definition_id": position["id"]}
                    ],
                }
            ],
        },
    )
    readings = api(f"/dashboards/{board['id']}/data", 200, token=owner)
    assert readings[0]["bindings"][0]["points"][0]["value"] == gps
    assert len(readings[0]["bindings"][0]["points"]) == 2
    api(f"/dashboards/{board['id']}/data", 404, token=visitor)
    api(f"/devices/{car}/telemetry", 403, token=admin)

    url = f"/admin/audit?action=command.requested&correlation_id={request.command_id}"
    audit = api(url, 200, token=admin)
    assert len(audit) == 1 and audit[0]["resource_type"] == "command"
    assert "parameters" not in audit[0] and "email" not in audit[0]
    totals = api("/admin/notifications?hours=24", 200, token=admin)
    assert totals["email"]["accepted"] >= 1 and totals["in_app"]["accepted"] >= 1
    assert "title" not in totals["email"] and "requested_email" not in totals["email"]
    print("Agriculture MQTT, prise HTTP acquittée, suivi GPS, notifications et audit vérifiés.")


if __name__ == "__main__":
    run()
