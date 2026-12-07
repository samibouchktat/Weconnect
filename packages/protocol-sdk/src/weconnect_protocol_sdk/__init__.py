from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, ClassVar, Never, Protocol
from uuid import UUID

from pydantic import JsonValue
from weconnect_contracts.events import CommandEnvelope, EventEnvelope
from weconnect_contracts.telemetry import DeviceConfiguration

ENTRY_POINT_GROUP = "weconnect.protocols"
SDK_API_VERSION = 1


class RegistryUnavailable(Exception):
    """A Gateway dependency is temporarily unavailable."""


async def unavailable(*_args) -> Never:
    raise RegistryUnavailable


def routes_unavailable(_router: Any) -> None:
    raise RegistryUnavailable


class PendingCommands(Protocol):
    async def put(self, command: CommandEnvelope) -> None: ...
    async def pending(self, device_id: UUID) -> list[UUID]: ...
    async def remove(self, device_id: UUID, command_id: UUID) -> None: ...


@dataclass(frozen=True, slots=True)
class GatewayContext:
    publish: Callable[[EventEnvelope], Awaitable[None]]
    verify_device: Callable[[str, str, str], Awaitable[DeviceConfiguration | None]] = unavailable
    device_configuration: Callable[[UUID], Awaitable[DeviceConfiguration | None]] = unavailable
    mount_http: Callable[[Any], None] = routes_unavailable
    command_delivery: Callable[[UUID], Awaitable[CommandEnvelope | None]] = unavailable
    command_ack_allowed: Callable[[UUID, UUID], Awaitable[bool]] = unavailable
    pending_commands: PendingCommands | None = None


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
