"""Exercise a real MQTT rule source, an HTTP actuator, and the two alert channels."""

import json
import os
import runpy
from pathlib import Path
from urllib.request import urlopen
from uuid import UUID, uuid4

from websockets.sync.client import connect

shared = runpy.run_path(str(Path(__file__).with_name("Test-Commands.py")))
api, login, wait_for, HttpCommands = (
    shared[name] for name in ("api", "login", "wait_for", "HttpCommands")
)
telemetry = shared["shared"]
BASE, MQTT_PORT, MqttSender, message, expect_event = (
    telemetry[name] for name in ("BASE", "MQTT_PORT", "MqttSender", "message", "expect_event")
)
MAIL = os.environ["WE_CONNECT_RECIPE_MAILPIT_URL"]


def run():
    admin = login(os.environ["WE_CONNECT_RECIPE_ADMIN"], os.environ["WE_CONNECT_RECIPE_PASSWORD"])
    marker = uuid4().hex[:12]
    password = uuid4().hex
    client_email = f"automation-{marker}@example.org"
    tokens = []
    for email in (client_email, f"automation-foreign-{marker}@example.org"):
        api(
            "/users",
            201,
            method="POST",
            token=admin,
            body={
                "email": email,
                "password": password,
                "first_name": "Recette",
                "last_name": "Automatisation",
                "email_verified": True,
            },
        )
        tokens.append(login(email, password))
    owner, other = tokens

    profile = api(
        "/device-profiles",
        201,
        method="POST",
        token=owner,
        body={
            "name": "Serre – recette ECA",
            "visibility": "PRIVATE",
            "telemetry": [
                {
                    "key": "humidity",
                    "label": "Humidité",
                    "data_type": "NUMBER",
                    "unit": "%",
                    "constraints": {"minimum": 0, "maximum": 100},
                }
            ],
            "commands": [
                {
                    "key": "set_power",
                    "label": "Irriguer",
                    "parameters": [{"key": "enabled", "label": "Marche", "data_type": "BOOLEAN"}],
                }
            ],
        },
    )
    enrolled = {
        protocol: api(
            "/devices",
            201,
            method="POST",
            token=owner,
            body={
                "name": label,
                "profile_id": profile["id"],
                "protocol_id": protocol,
            },
        )
        for protocol, label in (("mqtt", "Capteur de serre"), ("http", "Pompe de recette"))
    }
    measure = profile["telemetry"][0]["id"]
    title = f"Irrigation {marker}"
    body = {
        "name": title,
        "device_id": enrolled["mqtt"]["device"]["id"],
        "trigger_definition_id": measure,
        "cooldown_seconds": 0,
        "conditions": [{"definition_id": measure, "operator": "LT", "value": 30}],
        "actions": [
            {
                "kind": "COMMAND",
                "device_id": enrolled["http"]["device"]["id"],
                "definition_id": profile["commands"][0]["id"],
                "parameters": {"enabled": True},
            },
            {"kind": "IN_APP", "severity": "WARNING", "title": title, "message": "Sol trop sec."},
            {"kind": "EMAIL", "severity": "WARNING", "title": title, "message": "Sol trop sec."},
        ],
    }
    rule = api("/rules", 201, method="POST", token=owner, body=body)
    path = f"/rules/{rule['id']}"
    api(path, 404, token=other)
    api(path, 403, token=admin)
    dry = api(path + "/dry-run", 200, method="POST", token=owner, body={"values": {"humidity": 18}})
    assert dry["decision"] == "TRIGGERED" and len(dry["actions"]) == 3
    http = enrolled["http"]["credential"]
    mqtt = enrolled["mqtt"]["credential"]
    actuator = HttpCommands(BASE, http["identifier"], http["secret"])
    assert not actuator.poll()
    assert api(path + "/executions", 200, token=owner) == []
    assert api("/notifications", 200, token=owner)["unread"] == 0
    api(path, 200, method="PATCH", token=owner, body={"enabled": True, "revision": 1})
    ticket = api("/ws-ticket", 201, method="POST", token=owner, body={"notifications": True})[
        "ticket"
    ]
    ws_url = BASE.replace("http://", "ws://", 1) + "/ws"

    def history():
        return api(path + "/executions", 200, token=owner)

    def notify(result):
        return next((item for item in result["items"] if item["title"] == title), None)

    def email():
        with urlopen(MAIL + "/api/v1/messages", timeout=4) as response:
            return next(
                (item for item in json.load(response)["messages"] if item["Subject"] == title), None
            )

    def publish(sensor, sample):
        result = sensor.publish(UUID(body["device_id"]), sample)
        assert not result.is_failure

    with (
        connect(ws_url, origin=BASE, open_timeout=8) as live,
        MqttSender("127.0.0.1", MQTT_PORT, mqtt["identifier"], mqtt["secret"]) as sensor,
    ):
        live.send(ticket)
        expect_event(live, "subscribed")
        first = message({"humidity": 18})
        publish(sensor, first)
        expect_event(live, "notification.created")
        command = wait_for(actuator.poll, "Automation command not routed to HTTP")[0]
        assert command.command_key == "set_power" and command.parameters == {"enabled": True}
        assert actuator.acknowledge(command.command_id, True) == 202
        alert = wait_for(lambda: notify(api("/notifications", 200, token=owner)), "No in-app alert")
        api(f"/notifications/{alert['id']}", 404, method="PATCH", token=other, body={"read": True})
        api(f"/notifications/{alert['id']}", 200, method="PATCH", token=owner, body={"read": True})
        assert api("/notifications", 200, token=owner)["unread"] == 0
        delivered = wait_for(email, "Mailpit did not receive the automated message")
        assert client_email in {entry["Address"] for entry in delivered["To"]}

        def settled():
            rows = history()
            return (
                rows
                if [i["status"] for i in rows[0]["actions"]]
                == ["SUCCEEDED", "ACCEPTED", "ACCEPTED"]
                else None
            )

        wait_for(settled, "History did not show ACK and both alert channels")
        publish(sensor, first)
        publish(sensor, message({"humidity": 20}))
        wait_for(
            lambda: any(
                row["value"] == 20
                for row in api(f"/devices/{body['device_id']}/telemetry/latest", 200, token=owner)
            ),
            "Second true sample not logged",
        )
        assert len(history()) == 1
        publish(sensor, message({"humidity": 55}))
        wait_for(
            lambda: any(
                row["value"] == 55
                for row in api(f"/devices/{body['device_id']}/telemetry/latest", 200, token=owner)
            ),
            "Rearm sample not logged",
        )
        publish(sensor, message({"humidity": 18}))
        wait_for(lambda: len(history()) == 2, "Rule did not rearm")
        second = wait_for(actuator.poll, "Second command did not arrive")[0]
        assert second.command_id != command.command_id
        assert actuator.acknowledge(second.command_id, True) == 202

    print(
        "MQTT → ECA → HTTP et ACK, alertes privées, WebSocket, Mailpit, "
        "Dry Run et réarmement vérifiés."
    )


if __name__ == "__main__":
    run()
