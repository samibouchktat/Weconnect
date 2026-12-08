"""Test-only plugin for discovery, configuration metadata and lifecycle."""

from pydantic import JsonValue
from weconnect_contracts.events import CommandEnvelope
from weconnect_protocol_sdk import (
    SDK_API_VERSION,
    GatewayContext,
    ProtocolAdapter,
    RegistryUnavailable,
)


class IntegrationProbe(ProtocolAdapter):
    protocol_id = "integration_probe"
    sdk_api_version = SDK_API_VERSION
    display_name = "Sonde d’intégration · recette"

    def __init__(self) -> None:
        self.started = False

    def configuration_schema(self) -> dict[str, JsonValue]:
        return {
            "type": "object",
            "additionalProperties": False,
            "required": ["station"],
            "properties": {
                "station": {
                    "type": "string",
                    "title": "Station de recette",
                    "minLength": 1,
                    "maxLength": 40,
                },
                "active": {"type": "boolean", "title": "Marqueur de recette", "default": True},
            },
        }

    async def start(self, _context: GatewayContext) -> None:
        self.started = True

    async def stop(self) -> None:
        self.started = False

    async def dispatch_command(self, _command: CommandEnvelope) -> None:
        raise RegistryUnavailable

    async def health_check(self) -> bool:
        return self.started
