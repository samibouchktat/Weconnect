"""Recevoir et confirmer les commandes d’un actionneur simulé WEConnect."""

import argparse
import json
import sqlite3
from datetime import UTC, datetime
from getpass import getpass
from pathlib import Path
from queue import Empty, Queue
from tempfile import gettempdir
from threading import Event
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from uuid import UUID

from send_telemetry import MqttSender, NoRedirect
from weconnect_contracts.events import CommandEnvelope


class SimulatedActuator:
    def __init__(self, state_file: Path):
        self.db = sqlite3.connect(state_file)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS received (command_id TEXT PRIMARY KEY, success INTEGER)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS equipment (id INTEGER PRIMARY KEY, enabled INTEGER)"
        )

    def apply(self, command: CommandEnvelope) -> bool | None:
        if command.expires_at <= datetime.now(UTC):
            return None
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            known = self.db.execute(
                "SELECT success FROM received WHERE command_id = ?", (str(command.command_id),)
            ).fetchone()
            if known is not None:
                return bool(known[0])
            value = command.parameters.get("enabled")
            success = command.command_key == "set_power" and type(value) is bool
            if success:
                self.db.execute(
                    "INSERT INTO equipment VALUES (1, ?) "
                    "ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled",
                    (int(value),),
                )
            self.db.execute(
                "INSERT INTO received VALUES (?, ?)", (str(command.command_id), int(success))
            )
            return success

    def enabled(self) -> bool:
        row = self.db.execute("SELECT enabled FROM equipment WHERE id = 1").fetchone()
        return bool(row and row[0])

    def close(self):
        self.db.close()


class HttpCommands:
    def __init__(self, base: str, identifier: str, secret: str):
        self.url = base.rstrip("/") + "/iot/v1/commands"
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {secret}",
            "X-Device-Id": identifier,
        }
        self.opener = build_opener(NoRedirect())

    def poll(self) -> list[CommandEnvelope]:
        with self.opener.open(Request(self.url, headers=self.headers), timeout=10) as reply:
            items = json.load(reply)
        return [CommandEnvelope.model_validate(item) for item in items]

    def acknowledge(self, command_id: UUID, success: bool) -> int:
        request = Request(
            f"{self.url}/{command_id}/ack",
            headers=self.headers,
            method="POST",
            data=json.dumps({"success": success}).encode(),
        )
        try:
            with self.opener.open(request, timeout=10) as reply:
                return reply.status
        except HTTPError as error:
            return error.code


class MqttCommands(MqttSender):
    def __init__(self, host: str, port: int, device_id: UUID, identifier: str, secret: str):
        super().__init__(host, port, identifier, secret)
        self.device_id = device_id
        self.path = f"weconnect/devices/{device_id}"
        self.messages: Queue[bytes] = Queue(maxsize=100)
        self.subscription = Event()
        self.suback = []
        self.client.on_subscribe = self._subscribed
        self.client.on_message = self._received

    def _subscribed(self, _client, _userdata, _mid, reasons, _properties):
        self.suback = reasons
        self.subscription.set()

    def _received(self, _client, _userdata, message):
        if message.topic == self.path + "/commands" and not self.messages.full():
            self.messages.put_nowait(message.payload)

    def subscribe(self, topic: str) -> bool:
        self.subscription.clear()
        self.client.subscribe(topic, qos=1)
        if not self.subscription.wait(7):
            raise TimeoutError("Aucun SUBACK reçu.")
        return bool(self.suback and all(not reason.is_failure for reason in self.suback))

    def __enter__(self):
        super().__enter__()
        if self.connection_code.is_failure or not self.subscribe(self.path + "/commands"):
            self.close()
            raise RuntimeError("Abonnement aux commandes refusé.")
        return self

    def receive(self, timeout: float = 10) -> CommandEnvelope:
        return CommandEnvelope.model_validate_json(self.messages.get(timeout=timeout))

    def acknowledge(self, command_id: UUID, success: bool):
        self.acknowledged.clear()
        self.client.publish(
            self.path + "/ack",
            json.dumps({"command_id": str(command_id), "success": success}),
            qos=1,
            retain=False,
        )
        if not self.acknowledged.wait(7):
            raise TimeoutError("Aucun PUBACK reçu.")
        return self.publish_code


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("protocol", choices=["http", "mqtt"])
    parser.add_argument("--identifier", required=True)
    parser.add_argument("--device-id", type=UUID, required=True)
    parser.add_argument("--http-url", default="http://127.0.0.1:18080")
    parser.add_argument("--mqtt-host", default="127.0.0.1")
    parser.add_argument("--mqtt-port", default=11883, type=int)
    args = parser.parse_args()
    secret = getpass("Secret de l’équipement : ")
    actuator = SimulatedActuator(Path(gettempdir()) / f"weconnect-actuator-{args.device_id}.db")
    print("Actionneur simulé à l’écoute. Commande reconnue : set_power (enabled booléen).")

    def handle(receiver, command):
        if command.device_id != args.device_id:
            return
        success = actuator.apply(command)
        if success is None:
            return
        result = receiver.acknowledge(command.command_id, success)
        if (args.protocol == "http" and result != 202) or (
            args.protocol == "mqtt" and (result.is_failure or result.value == 16)
        ):
            raise RuntimeError("Confirmation refusée.")
        print(f"{command.command_key} : {'confirmée' if success else 'rejetée'} (simulation)")

    try:
        if args.protocol == "http":
            receiver = HttpCommands(args.http_url, args.identifier, secret)
            while True:
                for command in receiver.poll():
                    handle(receiver, command)
                sleep(2)
        else:
            with MqttCommands(
                args.mqtt_host, args.mqtt_port, args.device_id, args.identifier, secret
            ) as receiver:
                while True:
                    try:
                        command = receiver.receive(timeout=2)
                    except Empty:
                        continue
                    handle(receiver, command)
    except KeyboardInterrupt:
        print("Simulation arrêtée.")
    finally:
        actuator.close()


if __name__ == "__main__":
    main()
