"""Send one explicitly simulated message to an enrolled WEConnect device."""

import argparse
import json
from datetime import UTC, datetime
from getpass import getpass
from threading import Event
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID, uuid4

from paho.mqtt.client import CallbackAPIVersion, Client, MQTTv5


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def send_http(base: str, identifier: str, secret: str, payload: bytes) -> int:
    request = Request(
        base.rstrip("/") + "/iot/v1/telemetry",
        method="POST",
        headers={
            "Authorization": f"Bearer {secret}",
            "X-Device-Id": identifier,
            "Content-Type": "application/json",
        },
        data=payload,
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            return response.status
    except HTTPError as error:
        return error.code


class MqttSender:
    def __init__(self, host: str, port: int, identifier: str, secret: str):
        self.host = host
        self.port = port
        self.connected = Event()
        self.acknowledged = Event()
        self.connection_code = None
        self.publish_code = None
        self.client = Client(CallbackAPIVersion.VERSION2, client_id=identifier, protocol=MQTTv5)
        self.client.username_pw_set(identifier, secret)
        self.client.on_connect = self._connected
        self.client.on_publish = self._published

    def _connected(self, _client, _userdata, _flags, reason, _properties) -> None:
        self.connection_code = reason
        self.connected.set()

    def _published(self, _client, _userdata, _mid, reason, _properties) -> None:
        self.publish_code = reason
        self.acknowledged.set()

    def __enter__(self):
        self.client.connect(self.host, self.port)
        self.client.loop_start()
        if not self.connected.wait(7):
            self.close()
            raise TimeoutError("Aucune réponse CONNACK reçue.")
        return self

    def __exit__(self, *_args):
        self.close()

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()

    def publish(self, device_id: UUID, payload: bytes):
        if self.connection_code is None or self.connection_code.is_failure:
            raise RuntimeError("La connexion MQTT a été refusée.")
        self.acknowledged.clear()
        self.client.publish(f"weconnect/devices/{device_id}/telemetry", payload, qos=1)
        if not self.acknowledged.wait(7):
            raise TimeoutError("Aucun PUBACK MQTT reçu.")
        return self.publish_code


def message(values: dict, message_id: UUID | None = None) -> bytes:
    return json.dumps(
        {
            "message_id": str(message_id or uuid4()),
            "measured_at": datetime.now(UTC).isoformat(),
            "values": values,
        },
        ensure_ascii=False,
        allow_nan=False,
    ).encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("protocol", choices=["http", "mqtt"])
    parser.add_argument("--identifier", required=True, help="Identifiant de connexion WEConnect")
    parser.add_argument("--device-id", type=UUID, help="UUID de l’équipement, requis en MQTT")
    parser.add_argument("--values", required=True, help="Objet JSON conforme au profil")
    parser.add_argument("--http-url", default="http://127.0.0.1:18080")
    parser.add_argument("--mqtt-host", default="127.0.0.1")
    parser.add_argument("--mqtt-port", default=11883, type=int)
    args = parser.parse_args()
    if args.protocol == "mqtt" and args.device_id is None:
        parser.error("--device-id est requis en MQTT")
    try:
        values = json.loads(args.values)
        if not isinstance(values, dict) or not values:
            raise ValueError
        payload = message(values)
    except ValueError:
        parser.error("--values doit contenir un objet JSON de mesures non vide.")
    secret = getpass("Secret de l’équipement : ")
    if args.protocol == "http":
        status = send_http(args.http_url, args.identifier, secret, payload)
        if status != 202:
            raise SystemExit(f"Envoi HTTP refusé ({status}).")
        print("Message simulé reçu par le Gateway (HTTP 202).")
    else:
        with MqttSender(args.mqtt_host, args.mqtt_port, args.identifier, secret) as sender:
            reason = sender.publish(args.device_id, payload)
            if reason.is_failure or reason.value == 16:
                raise SystemExit(f"Message MQTT refusé ou sans abonné ({reason}).")
            print("Message simulé reçu par Mosquitto (PUBACK).")


if __name__ == "__main__":
    main()
