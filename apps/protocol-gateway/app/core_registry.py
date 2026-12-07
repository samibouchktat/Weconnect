import asyncio
from uuid import UUID

from httpx2 import AsyncClient, RequestError
from pydantic import SecretStr, ValidationError
from weconnect_contracts.events import CommandEnvelope
from weconnect_contracts.telemetry import DeviceConfiguration
from weconnect_protocol_sdk import RegistryUnavailable


class CoreRegistry:
    def __init__(self, client: AsyncClient, token: SecretStr | None) -> None:
        self._client = client
        self._token = token

    async def _response(self, method: str, path: str, **kwargs):
        if self._token is None:
            raise RegistryUnavailable
        headers = {"Authorization": f"Bearer {self._token.get_secret_value()}"}
        try:
            async with asyncio.timeout(3):
                response = await self._client.request(method, path, headers=headers, **kwargs)
            return response
        except (RequestError, TimeoutError):
            raise RegistryUnavailable from None

    async def _request(self, method: str, path: str, schema=DeviceConfiguration, **kwargs):
        response = await self._response(method, path, **kwargs)
        try:
            if (method, response.status_code) in {("POST", 401), ("GET", 404)}:
                return None
            if response.status_code != 200:
                raise RegistryUnavailable
            return schema.model_validate_json(response.content)
        except ValidationError:
            raise RegistryUnavailable from None

    async def verify(
        self, identifier: str, secret: str, protocol_id: str
    ) -> DeviceConfiguration | None:
        return await self._request(
            "POST",
            "/internal/v1/device-access/verify",
            json={"identifier": identifier, "secret": secret, "protocol_id": protocol_id},
        )

    async def delivery(self, command_id: UUID) -> CommandEnvelope | None:
        return await self._request(
            "GET", f"/internal/v1/commands/{command_id}/delivery", schema=CommandEnvelope
        )

    async def command_ack_allowed(self, device_id: UUID, command_id: UUID) -> bool:
        reply = await self._response(
            "GET", f"/internal/v1/commands/{command_id}/devices/{device_id}"
        )
        if reply.status_code not in {204, 404}:
            raise RegistryUnavailable
        return reply.status_code == 204

    async def configuration(self, device_id: UUID) -> DeviceConfiguration | None:
        return await self._request("GET", f"/internal/v1/devices/{device_id}/configuration")
