from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import ClassVar

from pydantic import JsonValue
from weconnect_contracts.events import CommandEnvelope, EventEnvelope

ENTRY_POINT_GROUP = "weconnect.protocols"
SDK_API_VERSION = 1


@dataclass(frozen=True, slots=True)
class GatewayContext:
    publish: Callable[[EventEnvelope], Awaitable[None]]


class ProtocolAdapter(ABC):
    protocol_id: ClassVar[str]
    sdk_api_version: ClassVar[int]
    display_name: ClassVar[str | None] = None
    capabilities: ClassVar[tuple[str, ...]] = ()

    @abstractmethod
    def configuration_schema(self) -> dict[str, JsonValue]:
        """Return the JSON Schema for the protocol's settings."""

    @abstractmethod
    async def start(self, context: GatewayContext) -> None:
        """Acquire transport resources."""

    @abstractmethod
    async def stop(self) -> None:
        """Release resources, including after an incomplete start."""

    @abstractmethod
    async def dispatch_command(self, command: CommandEnvelope) -> None:
        """Dispatch a command through the transport."""

    @abstractmethod
    async def health_check(self) -> bool:
        """Return whether the transport is ready."""
