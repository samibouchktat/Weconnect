import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from httpx2 import AsyncClient, RequestError
from pydantic import BaseModel, Field
from weconnect_contracts.health import Check, HealthReport

from app.core.health import Resources, get_resources, readiness_report
from app.modules.auth.dependencies import AdminUser

router = APIRouter(tags=["Supervision"])
INTERNAL_READINESS = (
    ("core-worker", "http://core-worker:8001/health/ready"),
    ("protocol-gateway", "http://protocol-gateway:8000/health/ready"),
)


class ServiceSnapshot(BaseModel):
    service: str
    status: Literal["up", "down", "unreachable"]
    checks: dict[str, Check] = Field(default_factory=dict)


async def monitoring_client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(timeout=4, trust_env=False, follow_redirects=False) as client:
        yield client


async def remote_readiness(client: AsyncClient, service: str, url: str) -> ServiceSnapshot:
    try:
        async with asyncio.timeout(4):
            response = await client.get(url)
        expected = {200: Check.UP, 503: Check.DOWN}.get(response.status_code)
        if expected is not None:
            report = HealthReport.model_validate_json(response.content)
            if report.service == service and report.status == expected:
                return ServiceSnapshot.model_validate(report.model_dump())
    except (RequestError, TimeoutError, ValueError):
        pass
    return ServiceSnapshot(service=service, status="unreachable")


@router.get("/admin/health", response_model=list[ServiceSnapshot])
async def service_health(
    _admin: AdminUser,
    resources: Annotated[Resources, Depends(get_resources)],
    client: Annotated[AsyncClient, Depends(monitoring_client)],
) -> list[ServiceSnapshot]:
    core, *remote = await asyncio.gather(
        readiness_report(resources, "core-api"),
        *(remote_readiness(client, service, url) for service, url in INTERNAL_READINESS),
    )
    return [ServiceSnapshot.model_validate(core.model_dump()), *remote]


@router.get("/openapi.json", include_in_schema=False)
async def openapi_contract(request: Request, _admin: AdminUser):
    return request.app.openapi()
