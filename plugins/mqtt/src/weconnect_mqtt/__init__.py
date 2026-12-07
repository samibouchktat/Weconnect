import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime
from uuid import UUID

from paho.mqtt.client import MQTT_ERR_SUCCESS, CallbackAPIVersion, Client, MQTTMessage, MQTTv5
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties
from pydantic import JsonValue, SecretStr, ValidationError
from pydantic_settings import BaseSettings
from weconnect_contracts.commands import MqttAck, transport_event
from weconnect_contracts.events import CommandEnvelope
from weconnect_contracts.telemetry import MAX_MESSAGE_BYTES, TelemetryMessage, telemetry_received
from weconnect_protocol_sdk import (
    SDK_API_VERSION,
    GatewayContext,
    ProtocolAdapter,
    RegistryUnavailable,
)

logger = logging.getLogger(__name__)
TELEMETRY_TOPIC = "weconnect/devices/+/telemetry"
ACK_TOPIC = "weconnect/devices/+/ack"


class MqttSettings(BaseSettings):
    mqtt_host: str = "mosquitto"
    mqtt_port: int = 1883
    mqtt_gateway_password: SecretStr


class MqttAdapter(ProtocolAdapter):
    protocol_id = "mqtt"
    sdk_api_version = SDK_API_VERSION
    display_name = "MQTT"
    capabilities = ("telemetry", "commands")

    def configuration_schema(self) -> dict[str, JsonValue]:
        return {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "qos": {
                    "title": "Qualité de service",
                    "type": "integer",
                    "enum": [0, 1],
                    "default": 1,
                },
                "keep_alive_seconds": {
                    "title": "Maintien de connexion (s)",
                    "type": "integer",
                    "minimum": 15,
                    "maximum": 120,
                    "default": 60,
                },
            },
        }

    async def start(self, context: GatewayContext) -> None:
        settings = MqttSettings()
        self._context = context
        self._loop = asyncio.get_running_loop()
        self._ready = False
        self._queue: asyncio.Queue[tuple[MQTTMessage, datetime, int]] = asyncio.Queue(maxsize=32)
        self._generation = 0
        self._outbound: dict[int, asyncio.Future[bool]] = {}
        self._task = asyncio.create_task(self._consume())
        self._client = Client(
            CallbackAPIVersion.VERSION2,
            client_id="weconnect-gateway",
            protocol=MQTTv5,
            manual_ack=True,
        )
        self._client.username_pw_set(
            "weconnect-gateway", settings.mqtt_gateway_password.get_secret_value()
        )
        self._client.on_connect = self._connect
        self._client.on_subscribe = self._subscribed
        self._client.on_disconnect = self._disconnect
        self._client.on_message = self._receive
        self._client.on_publish = self._published
        self._client.reconnect_delay_set(min_delay=1, max_delay=10)
        connect = Properties(PacketTypes.CONNECT)
        connect.SessionExpiryInterval = 86400
        connect.ReceiveMaximum = 1
        self._client.connect_async(
            settings.mqtt_host, settings.mqtt_port, clean_start=False, properties=connect
        )
        self._client.loop_start()

    def _connect(self, client, _userdata, _flags, reason, _properties) -> None:
        if not reason.is_failure:
            client.subscribe([(TELEMETRY_TOPIC, 1), (ACK_TOPIC, 1)])

    def _disconnect(self, _client, _userdata, _flags, _reason, _properties) -> None:
        self._loop.call_soon_threadsafe(self._invalidate)

    def _invalidate(self) -> None:
        self._ready = False
        self._generation += 1
        for future in self._outbound.values():
            if not future.done():
                future.set_result(False)
        while not self._queue.empty():
            self._queue.get_nowait()

    def _subscribed(self, _client, _userdata, _mid, reasons, _properties) -> None:
        self._loop.call_soon_threadsafe(
            setattr, self, "_ready", all(not r.is_failure for r in reasons)
        )

    def _published(self, _client, _userdata, mid, reason, _properties) -> None:
        self._loop.call_soon_threadsafe(
            self._complete_publish, mid, not reason.is_failure and reason.value != 16
        )

    def _complete_publish(self, mid: int, delivered: bool) -> None:
        future = self._outbound.get(mid)
        if future is not None and not future.done():
            future.set_result(delivered)

    def _receive(self, _client, _userdata, message: MQTTMessage) -> None:
        self._loop.call_soon_threadsafe(self._schedule, message, datetime.now(UTC))

    def _schedule(self, message: MQTTMessage, timestamp: datetime) -> None:
        if message.qos == 0 and self._queue.qsize() >= self._queue.maxsize - 1:
            logger.warning("mqtt_ingress_busy qos=0")
            return
        self._queue.put_nowait((message, timestamp, self._generation))

    async def _consume(self) -> None:
        while True:
            message, timestamp, generation = await self._queue.get()
            await self._ingest(message, timestamp, generation)

    async def _ingest(self, message: MQTTMessage, timestamp: datetime, generation: int) -> None:
        try:
            if message.retain or len(message.payload) > MAX_MESSAGE_BYTES:
                raise ValueError
            _, _, identifier, channel = message.topic.split("/")
            device_id = UUID(identifier)
            if channel == "ack":
                body = MqttAck.model_validate_json(message.payload)
            elif channel == "telemetry":
                body = TelemetryMessage.model_validate_json(message.payload)
            else:
                raise ValueError
        except (IndexError, ValidationError, ValueError):
            logger.warning("mqtt_invalid_telemetry")
        else:
            retry = 0
            while generation == self._generation:
                try:
                    device = await self._context.device_configuration(device_id)
                    if device is not None and device.protocol_id == self.protocol_id:
                        if isinstance(body, MqttAck):
                            allowed = await self._context.command_ack_allowed(
                                device_id, body.command_id
                            )
                            if allowed:
                                await self._context.publish(
                                    transport_event(
                                        device_id, body.command_id, success=body.success
                                    )
                                )
                        else:
                            await self._context.publish(telemetry_received(body, device, timestamp))
                    break
                except RegistryUnavailable:
                    retry += 1
                    logger.warning("mqtt_ingress_retry attempt=%s", retry)
                    await asyncio.sleep(min(15, 2 ** min(retry, 4)))
        if (
            generation == self._generation
            and message.qos
            and self._client.ack(message.mid, message.qos) != MQTT_ERR_SUCCESS
        ):
            logger.warning("mqtt_puback_failed")

    async def stop(self) -> None:
        client = getattr(self, "_client", None)
        if client is None:
            return
        self._ready = False
        client.disconnect()
        await asyncio.to_thread(client.loop_stop)
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    async def dispatch_command(self, command: CommandEnvelope) -> None:
        remaining = int((command.expires_at - datetime.now(UTC)).total_seconds())
        if not self._ready or not self._client.is_connected() or remaining <= 0:
            raise RegistryUnavailable
        properties = Properties(PacketTypes.PUBLISH)
        properties.MessageExpiryInterval = remaining
        receipt = self._client.publish(
            f"weconnect/devices/{command.device_id}/commands",
            command.model_dump_json(),
            qos=1,
            retain=False,
            properties=properties,
        )
        if receipt.rc != MQTT_ERR_SUCCESS:
            raise RegistryUnavailable
        future = self._loop.create_future()
        self._outbound[receipt.mid] = future
        try:
            async with asyncio.timeout(min(3, remaining)):
                if not await future:
                    raise RegistryUnavailable
            await self._context.publish(transport_event(command.device_id, command.command_id))
        finally:
            self._outbound.pop(receipt.mid, None)

    async def health_check(self) -> bool:
        return self._ready and self._client.is_connected()
