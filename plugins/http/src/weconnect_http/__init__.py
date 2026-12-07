from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, JsonValue, ValidationError
from weconnect_contracts.commands import DeviceAck, transport_event
from weconnect_contracts.events import CommandEnvelope
from weconnect_contracts.telemetry import (
    MAX_MESSAGE_BYTES,
    DeviceConfiguration,
    TelemetryMessage,
    telemetry_received,
)
from weconnect_protocol_sdk import (
    SDK_API_VERSION,
    GatewayContext,
    ProtocolAdapter,
    RegistryUnavailable,
)


class IngressAccepted(BaseModel):
    event_id: UUID


class HttpAdapter(ProtocolAdapter):
    protocol_id = "http"
    sdk_api_version = SDK_API_VERSION
    display_name = "HTTP"
    capabilities = ("telemetry", "commands")

    def configuration_schema(self) -> dict[str, JsonValue]:
        return {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "poll_interval_seconds": {
                    "title": "Intervalle de lecture (s)",
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 60,
                    "default": 10,
                }
            },
        }

    async def start(self, context: GatewayContext) -> None:
        self._context = context
        router = APIRouter(tags=["HTTP IoT"])
        router.add_api_route(
            "/iot/v1/telemetry",
            self.receive,
            methods=["POST"],
            status_code=202,
            response_model=IngressAccepted,
        )
        router.add_api_route("/iot/v1/commands", self.poll, methods=["GET"])
        router.add_api_route(
            "/iot/v1/commands/{command_id}/ack",
            self.acknowledge,
            methods=["POST"],
            status_code=202,
            response_model=IngressAccepted,
        )
        context.mount_http(router)

    async def stop(self) -> None:
        self._context = None

    async def dispatch_command(self, command: CommandEnvelope) -> None:
        if self._context is None or self._context.pending_commands is None:
            raise RegistryUnavailable
        await self._context.pending_commands.put(command)

    async def health_check(self) -> bool:
        return self._context is not None

    async def authenticate(self, request: Request) -> tuple[GatewayContext, DeviceConfiguration]:
        context = self._context
        if context is None:
            raise HTTPException(503, "Transport indisponible.")
        identifier = request.headers.get("x-device-id", "")
        scheme, _, secret = request.headers.get("authorization", "").partition(" ")
        if (
            not identifier
            or len(identifier) > 80
            or scheme.lower() != "bearer"
            or not secret
            or len(secret) > 128
        ):
            raise HTTPException(401, "Identifiants d’équipement invalides.")
        try:
            device = await context.verify_device(identifier, secret, self.protocol_id)
        except RegistryUnavailable:
            raise HTTPException(503, "Registre des équipements indisponible.") from None
        if device is None:
            raise HTTPException(401, "Identifiants d’équipement invalides.")
        return context, device

    async def receive(self, request: Request) -> IngressAccepted:
        context, device = await self.authenticate(request)
        if (
            request.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            raise HTTPException(415, "Le contenu doit être en JSON.")
        payload = bytearray()
        async for chunk in request.stream():
            if len(payload) + len(chunk) > MAX_MESSAGE_BYTES:
                raise HTTPException(413, "Message trop volumineux.")
            payload.extend(chunk)
        try:
            body = TelemetryMessage.model_validate_json(payload)
        except ValidationError:
            raise HTTPException(422, "Message de télémétrie invalide.") from None
        event = telemetry_received(body, device)
        try:
            await context.publish(event)
        except RegistryUnavailable:
            raise HTTPException(503, "Réception temporairement indisponible.") from None
        return IngressAccepted(event_id=event.event_id)

    async def poll(self, request: Request, response: Response) -> list[CommandEnvelope]:
        context, device = await self.authenticate(request)
        queue = context.pending_commands
        if queue is None:
            raise HTTPException(503, "Commandes temporairement indisponibles.")
        commands = []
        try:
            for command_id in await queue.pending(device.device_id):
                command = await context.command_delivery(command_id)
                if (
                    command is None
                    or command.device_id != device.device_id
                    or command.protocol_id != self.protocol_id
                ):
                    # The Core may temporarily refuse an active command after suspension.
                    # Keep the entry until its original deadline or an authenticated ACK.
                    continue
                await context.publish(transport_event(device.device_id, command_id))
                commands.append(command)
        except RegistryUnavailable:
            raise HTTPException(503, "Commandes temporairement indisponibles.") from None
        response.headers["Cache-Control"] = "no-store"
        return commands

    async def acknowledge(
        self, command_id: UUID, body: DeviceAck, request: Request
    ) -> IngressAccepted:
        context, device = await self.authenticate(request)
        try:
            if not await context.command_ack_allowed(device.device_id, command_id):
                raise HTTPException(404, "Commande introuvable.")
            event = transport_event(device.device_id, command_id, success=body.success)
            await context.publish(event)
            if context.pending_commands is not None:
                await context.pending_commands.remove(device.device_id, command_id)
        except RegistryUnavailable:
            raise HTTPException(503, "Accusé temporairement indisponible.") from None
        return IngressAccepted(event_id=event.event_id)
