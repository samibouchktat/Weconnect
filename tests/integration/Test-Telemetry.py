"""Test the live vertical slice on a disposable development stack with a preseeded ADMIN."""

import json
import os
import sys
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "simulators"))
from send_telemetry import MqttSender, message, send_http  # noqa: E402

BASE = os.environ["WE_CONNECT_RECIPE_URL"]
MQTT_PORT = int(os.environ["WE_CONNECT_RECIPE_MQTT_PORT"])
ADMIN = os.environ["WE_CONNECT_RECIPE_ADMIN"]
PASSWORD = os.environ["WE_CONNECT_RECIPE_PASSWORD"]
API = "/api/v1"


def api(path, expected, *, method="GET", token=None, body=None):
    headers = {"Origin": BASE}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = Request(
        BASE + API + path,
        method=method,
        headers=headers,
        data=json.dumps(body).encode() if body is not None else None,
    )
    try:
        with urlopen(request, timeout=8) as response:
            code = response.status
            content = response.read()
    except HTTPError as error:
        code = error.code
        content = None
    assert code == expected, (path, code, expected)
    return json.loads(content) if content else None


def login(email, password):
    return api("/auth/login", 200, method="POST", body={"email": email, "password": password})[
        "access_token"
    ]


def wait_for(action, description):
    end = monotonic() + 15
    while monotonic() < end:
        if result := action():
            return result
        sleep(0.25)
    raise TimeoutError(description)


def expect_event(socket, kind, value=None):
    deadline = monotonic() + 12
    while (remaining := deadline - monotonic()) > 0:
        event = json.loads(socket.recv(timeout=remaining))
        if event["type"] == kind:
            if value is not None:
                assert event["telemetry"]["payload"]["values"]["temp"] == value
            return
    raise TimeoutError(kind)


def main():
    admin = login(ADMIN, PASSWORD)
    segment = uuid4().hex[:12]
    recipe_password = uuid4().hex + uuid4().hex
    accounts = []
    for name in ("Alpha", "Beta"):
        email = f"sprint3-{segment}-{name.lower()}@example.org"
        user = api(
            "/users",
            201,
            method="POST",
            token=admin,
            body={
                "email": email,
                "password": recipe_password,
                "first_name": name,
                "last_name": "Recette",
            },
        )
        accounts.append((user, login(email, recipe_password)))
    (owner, client), (_, other) = accounts
    config = {
        "name": "Recette télémétrie",
        "visibility": "PRIVATE",
        "telemetry": [
            {
                "key": "temp",
                "label": "Température",
                "data_type": "NUMBER",
                "unit": "°C",
                "constraints": {"minimum": -30, "maximum": 80},
            }
        ],
    }
    profile = api("/device-profiles", 201, method="POST", token=client, body=config)

    catalog = api("/admin/protocols/synchronize", 200, method="POST", token=admin, body={})
    assert all(
        item["installed"] and item["available"]
        for item in catalog
        if item["id"] in {"http", "mqtt"}
    )
    devices = {}
    for protocol in ("http", "mqtt"):
        devices[protocol] = api(
            "/devices",
            201,
            method="POST",
            token=client,
            body={
                "name": f"Recette {protocol.upper()}",
                "profile_id": profile["id"],
                "protocol_id": protocol,
                "connection_timeout": 10,
            },
        )
        assert devices[protocol]["credential"]["usable"]
        assert devices[protocol]["device"]["status"] == "PENDING"

    http_id = devices["http"]["device"]["id"]
    mqtt_id = UUID(devices["mqtt"]["device"]["id"])
    http = devices["http"]["credential"]
    mqtt = devices["mqtt"]["credential"]

    http_path = f"/devices/{http_id}"
    mqtt_path = f"/devices/{mqtt_id}"
    ws_url = BASE.replace("http://", "ws://", 1) + "/ws"
    api("/ws-ticket", 404, method="POST", token=other, body={"device_id": http_id})
    api("/ws-ticket", 403, method="POST", token=admin, body={"device_id": http_id})
    ticket = api("/ws-ticket", 201, method="POST", token=client, body={"device_id": http_id})[
        "ticket"
    ]

    with connect(ws_url, origin=BASE, open_timeout=6) as live:
        live.send(ticket)
        expect_event(live, "subscribed")
        bad_data = message({"temp": 128})
        assert send_http(BASE, http["identifier"], "wrong-secret", bad_data) == 401
        assert send_http(BASE, http["identifier"], http["secret"], bad_data) == 202
        valid = message({"temp": 23.5})
        assert send_http(BASE, http["identifier"], http["secret"], valid) == 202
        expect_event(live, "telemetry.updated", 23.5)
        assert send_http(BASE, http["identifier"], http["secret"], valid) == 202
        stored = api(http_path + "/telemetry", 200, token=client)["items"]
        assert [item["value"] for item in stored] == [23.5]
        assert api(http_path, 200, token=client)["status"] == "ONLINE"
        api(http_path + "/telemetry/latest", 404, token=other)
        api(http_path + "/telemetry/latest", 403, token=admin)

        with connect(ws_url, origin=BASE, open_timeout=6) as reused:
            reused.send(ticket)
            try:
                reused.recv(timeout=4)
            except ConnectionClosed as error:
                assert error.rcvd and error.rcvd.code == 1008
            else:
                raise AssertionError("Le ticket WebSocket a été réutilisé.")
    print("HTTP, validation, déduplication, historique, isolation et WebSocket vérifiés.")

    with MqttSender("127.0.0.1", MQTT_PORT, mqtt["identifier"], "wrong-secret") as unauthorized:
        assert unauthorized.connection_code.is_failure
    mqtt_ticket = api(
        "/ws-ticket", 201, method="POST", token=client, body={"device_id": str(mqtt_id)}
    )["ticket"]
    with connect(ws_url, origin=BASE, open_timeout=6) as live:
        live.send(mqtt_ticket)
        expect_event(live, "subscribed")
        with MqttSender("127.0.0.1", MQTT_PORT, mqtt["identifier"], mqtt["secret"]) as sender:
            assert not sender.connection_code.is_failure
            assert sender.publish(UUID(http_id), message({"temp": 44})).is_failure
            assert not sender.publish(mqtt_id, message({"temp": 29})).is_failure
            expect_event(live, "telemetry.updated", 29)
            stored = api(mqtt_path + "/telemetry/latest", 200, token=client)
            assert [item["value"] for item in stored] == [29]
            rotated = api(mqtt_path + "/credentials/rotate", 200, method="POST", token=client)
            assert sender.publish(mqtt_id, message({"temp": 30})).is_failure
        with MqttSender("127.0.0.1", MQTT_PORT, mqtt["identifier"], mqtt["secret"]) as revoked:
            assert revoked.connection_code.is_failure
        with MqttSender("127.0.0.1", MQTT_PORT, rotated["identifier"], rotated["secret"]) as sender:
            assert not sender.publish(mqtt_id, message({"temp": 31})).is_failure
            expect_event(live, "telemetry.updated", 31)
        wait_for(
            lambda: api(mqtt_path, 200, token=client)["status"] == "OFFLINE", "Inactivité MQTT"
        )
        api(f"/users/{owner['id']}", 200, method="PATCH", token=admin, body={"status": "SUSPENDED"})
        wait_for(lambda: closed(live), "Déconnexion WS après suspension")
        assert send_http(BASE, http["identifier"], http["secret"], message({"temp": 24})) == 401
    print("MQTT, ACL par équipement, rotation, inactivité et suspension vérifiés.")


def closed(socket):
    try:
        socket.recv(timeout=1)
    except ConnectionClosed as error:
        return bool(error.rcvd and error.rcvd.code == 1008)
    except TimeoutError:
        return False
    return False


if __name__ == "__main__":
    main()
