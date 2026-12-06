from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, JsonValue, ValidationError
from weconnect_contracts.events import CommandEnvelope
from weconnect_contracts.telemetry import MAX_MESSAGE_BYTES, TelemetryMessage, telemetry_received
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
        router = APIRouter(tags=["Télémétrie HTTP"])
        router.add_api_route(
            "/iot/v1/telemetry",
            self.receive,
            methods=["POST"],
            status_code=202,
            response_model=IngressAccepted,
        )
        context.mount_http(router)

    async def stop(self) -> None:
        self._context = None

    async def dispatch_command(self, command: CommandEnvelope) -> None:
        raise NotImplementedError("HTTP command transport is outside the telemetry sprint")

    async def health_check(self) -> bool:
        return self._context is not None

    async def receive(
        self,
        request: Request,
        identifier: Annotated[str | None, Header(alias="X-Device-Id")] = None,
        authorization: Annotated[str | None, Header()] = None,
    ) -> IngressAccepted:
        context = self._context
        if context is None:
            raise HTTPException(503, "Transport indisponible.")
        if not identifier or len(identifier) > 80 or not authorization:
            raise HTTPException(401, "Identifiants d’équipement invalides.")
        scheme, _, secret = authorization.partition(" ")
        if scheme.lower() != "bearer" or not secret or len(secret) > 128:
            raise HTTPException(401, "Identifiants d’équipement invalides.")
        try:
            device = await context.verify_device(identifier, secret, self.protocol_id)
        except RegistryUnavailable:
            raise HTTPException(503, "Registre des équipements indisponible.") from None
        if device is None:
            raise HTTPException(401, "Identifiants d’équipement invalides.")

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
