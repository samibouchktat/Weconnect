import re
from collections.abc import Iterable
from importlib.metadata import entry_points

from weconnect_protocol_sdk import ENTRY_POINT_GROUP, SDK_API_VERSION, ProtocolAdapter


class RegistryError(ValueError):
    """An installed adapter does not satisfy the gateway's SDK contract."""


class ProtocolRegistry:
    def __init__(self, adapters: Iterable[ProtocolAdapter] = ()) -> None:
        self._adapters: dict[str, ProtocolAdapter] = {}
        self._versions: dict[str, str] = {}
        for adapter in adapters:
            self.register(adapter)

    @classmethod
    def discover(cls) -> "ProtocolRegistry":
        registry = cls()
        declarations = entry_points(group=ENTRY_POINT_GROUP)
        if len({entry.name for entry in declarations}) != len(declarations):
            raise RegistryError("Duplicate protocol entry point")
        for entry in sorted(declarations, key=lambda item: item.name):
            factory = entry.load()
            adapter = factory()
            if (
                not isinstance(adapter, ProtocolAdapter)
                or getattr(adapter, "protocol_id", None) != entry.name
            ):
                raise RegistryError(f"Invalid adapter for entry point {entry.name}")
            registry.register(adapter)
            if entry.dist is not None:
                registry._versions[adapter.protocol_id] = entry.dist.version
        return registry

    def register(self, adapter: ProtocolAdapter) -> None:
        protocol_id = getattr(adapter, "protocol_id", None)
        if not isinstance(protocol_id, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", protocol_id):
            raise RegistryError("Invalid protocol ID")
        if getattr(adapter, "sdk_api_version", None) != SDK_API_VERSION:
            raise RegistryError(f"Incompatible SDK version for {protocol_id}")
        if protocol_id in self._adapters:
            raise RegistryError(f"Duplicate protocol ID: {protocol_id}")
        self._adapters[protocol_id] = adapter

    def version(self, protocol_id: str) -> str | None:
        return self._versions.get(protocol_id)

    def adapter(self, protocol_id: str) -> ProtocolAdapter | None:
        return self._adapters.get(protocol_id)

    def adapters(self) -> tuple[ProtocolAdapter, ...]:
        return tuple(self._adapters.values())
