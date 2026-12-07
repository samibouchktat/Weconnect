"""Valider le flux de commandes sur une pile Docker jetable."""

import json
import os
import runpy
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from websockets.sync.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "simulators"))
from receive_commands import HttpCommands, MqttCommands, SimulatedActuator  # noqa: E402

shared = runpy.run_path(str(Path(__file__).with_name("Test-Telemetry.py")))
api, login, wait_for = (shared[name] for name in ("api", "login", "wait_for"))
BASE, MQTT_PORT = (shared[name] for name in ("BASE", "MQTT_PORT"))


def run():
    admin = login(os.environ["WE_CONNECT_RECIPE_ADMIN"], os.environ["WE_CONNECT_RECIPE_PASSWORD"])
    password = uuid4().hex + uuid4().hex
    tokens = []
    for label in ("Pilotage", "Tiers"):
        email = f"sprint4-{uuid4().hex[:12]}@example.org"
        api(
            "/users",
            201,
            method="POST",
            token=admin,
            body={
                "email": email,
                "password": password,
                "first_name": label,
                "last_name": "Recette",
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
            "name": "Pompe de recette",
            "visibility": "PRIVATE",
            "commands": [
                {
                    "key": "set_power",
                    "label": "Mettre en marche",
                    "parameters": [{"key": "enabled", "label": "Marche", "data_type": "BOOLEAN"}],
                }
            ],
        },
    )
    devices = {}
    for transport in ("http", "mqtt"):
        devices[transport] = api(
            "/devices",
            201,
            method="POST",
            token=owner,
            body={
                "name": f"Actionneur {transport.upper()}",
                "profile_id": profile["id"],
                "protocol_id": transport,
            },
        )
    http_id, mqtt_id = (UUID(devices[key]["device"]["id"]) for key in ("http", "mqtt"))
    http_cred, mqtt_cred = (devices[key]["credential"] for key in ("http", "mqtt"))
    http = HttpCommands(BASE, http_cred["identifier"], http_cred["secret"])

    def create(device_id, *, request_id=None, expires_in=60):
        return api(
            f"/devices/{device_id}/commands",
            202,
            method="POST",
            token=owner,
            body={
                "command_key": "set_power",
                "parameters": {"enabled": True},
                "expires_in": expires_in,
                "request_id": str(request_id or uuid4()),
            },
        )

    def state(command_id):
        return api(f"/commands/{command_id}", 200, token=owner)["status"]

    ws_url = BASE.replace("http://", "ws://", 1) + "/ws"
    ticket = api("/ws-ticket", 201, method="POST", token=owner, body={"device_id": str(http_id)})[
        "ticket"
    ]
    with TemporaryDirectory() as scratch, connect(ws_url, origin=BASE, open_timeout=6) as live:
        live.send(ticket)
        assert json.loads(live.recv(timeout=5))["type"] == "subscribed"
        key = uuid4()
        first = create(http_id, request_id=key)
        assert first["status"] == "PENDING"
        assert create(http_id, request_id=key)["id"] == first["id"]
        command_id = UUID(first["id"])
        api(f"/commands/{command_id}", 404, token=other)
        api(f"/commands/{command_id}", 403, token=admin)
        queued = wait_for(lambda: http.poll(), "HTTP command never reached polling")[0]
        assert queued.command_id == command_id
        assert http.poll()[0].command_id == command_id
        wait_for(lambda: state(command_id) == "DISPATCHED", "HTTP dispatch status")
        file = Path(scratch) / "actuator.db"
        simulator = SimulatedActuator(file)
        try:
            assert simulator.apply(queued) is True
        finally:
            simulator.close()
        simulator = SimulatedActuator(file)
        try:
            assert simulator.apply(queued) is True
            assert simulator.db.execute("SELECT count(*) FROM received").fetchone()[0] == 1
        finally:
            simulator.close()
        assert http.acknowledge(command_id, True) == 202
        assert http.acknowledge(command_id, True) == 202
        wait_for(lambda: state(command_id) == "SUCCEEDED", "Application ACK HTTP")
        while (notice := json.loads(live.recv(timeout=8)))["type"] != "command.updated" or (
            notice["command"]["payload"]["status"] != "SUCCEEDED"
        ):
            pass
        assert notice["command"]["payload"]["command_id"] == str(command_id)
        assert http.poll() == []

    with MqttCommands(
        "127.0.0.1", MQTT_PORT, mqtt_id, mqtt_cred["identifier"], mqtt_cred["secret"]
    ) as mqtt:
        assert not mqtt.subscribe(f"weconnect/devices/{http_id}/commands")
        created = create(mqtt_id)
        mqtt_command = mqtt.receive(timeout=12)
        assert str(mqtt_command.command_id) == created["id"]
        assert state(mqtt_command.command_id) in {"PENDING", "DISPATCHED"}
        assert http.acknowledge(mqtt_command.command_id, True) == 404
        assert not mqtt.acknowledge(mqtt_command.command_id, True).is_failure
        wait_for(lambda: state(mqtt_command.command_id) == "SUCCEEDED", "Application ACK MQTT")
        rejected = create(mqtt_id)
        item = mqtt.receive(timeout=10)
        assert str(item.command_id) == rejected["id"]
        assert not mqtt.acknowledge(item.command_id, False).is_failure
        wait_for(lambda: state(item.command_id) == "FAILED", "MQTT failure ACK")

    expires = create(http_id, expires_in=10)
    wait_for(lambda: state(expires["id"]) == "EXPIRED", "Missing-ACK expiration")
    assert not http.poll()
    assert http.acknowledge(UUID(expires["id"]), True) == 202
    assert state(expires["id"]) == "EXPIRED"
    print("HTTP et MQTT : ACK applicatifs, idempotence, ACL, WebSocket et expiration vérifiés.")


if __name__ == "__main__":
    run()
