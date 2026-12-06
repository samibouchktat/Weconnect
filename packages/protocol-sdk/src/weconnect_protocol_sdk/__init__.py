from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, ClassVar
from uuid import UUID

from pydantic import JsonValue
from weconnect_contracts.events import CommandEnvelope, EventEnvelope
from weconnect_contracts.telemetry import DeviceConfiguration

ENTRY_POINT_GROUP = "weconnect.protocols"
SDK_API_VERSION = 1


class RegistryUnavailable(Exception):
    """A Gateway dependency is temporarily unavailable."""


async def unavailable(*_args) -> DeviceConfiguration | None:
    raise RegistryUnavailable


def routes_unavailable(_router: Any) -> None:
    raise RegistryUnavailable


@dataclass(frozen=True, slots=True)
class GatewayContext:
    publish: Callable[[EventEnvelope], Awaitable[None]]
    verify_device: Callable[[str, str, str], Awaitable[DeviceConfiguration | None]] = unavailable
    device_configuration: Callable[[UUID], Awaitable[DeviceConfiguration | None]] = unavailable
    mount_http: Callable[[Any], None] = routes_unavailable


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
