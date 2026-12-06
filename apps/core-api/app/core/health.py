import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from weconnect_contracts.health import Check, HealthReport

from app.core.database import create_engine
from app.core.settings import Settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class Resources:
    database: AsyncEngine
    redis: Redis

    async def postgres_available(self) -> bool:
        async with self.database.connect() as connection:
            return await connection.scalar(text("SELECT 1")) == 1

    async def redis_available(self) -> bool:
        return bool(await self.redis.ping())


@asynccontextmanager
async def core_resources(settings: Settings, service: str) -> AsyncIterator[Resources]:
    async with AsyncExitStack() as stack:
        database = create_engine(settings)
        stack.push_async_callback(database.dispose)
        redis = Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            password=settings.redis_password.get_secret_value(),
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        stack.push_async_callback(redis.aclose)
        logger.info("service_started service=%s", service)
        try:
            yield Resources(database, redis)
        finally:
            logger.info("service_stopping service=%s", service)


def get_resources(request: Request) -> Resources:
    return request.app.state.resources


async def probe(check: Callable[[], Awaitable[bool]]) -> Check:
    try:
        async with asyncio.timeout(3):
            return Check.UP if await check() else Check.DOWN
    except (TimeoutError, OSError, SQLAlchemyError, RedisError):
        return Check.DOWN


async def readiness_report(resources: Resources, service: str) -> HealthReport:
    postgres, redis = await asyncio.gather(
        probe(resources.postgres_available), probe(resources.redis_available)
    )
    return HealthReport.from_checks(service, {"postgresql": postgres, "redis": redis})


def create_service(service: str, *, settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with core_resources(settings or Settings(), service) as resources:
            app.state.resources = resources
            yield

    api = FastAPI(
        title=f"WEConnect {service}",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    router = APIRouter(tags=["Health"])

    @router.get("/health/live", response_model=HealthReport)
    async def live(response: Response) -> HealthReport:
        response.headers["Cache-Control"] = "no-store"
        return HealthReport(service=service, status=Check.UP)

    @router.get(
        "/health/ready",
        response_model=HealthReport,
        responses={503: {"model": HealthReport, "description": "Dependency unavailable"}},
    )
    async def ready(
        response: Response, resources: Annotated[Resources, Depends(get_resources)]
    ) -> HealthReport:
        report = await readiness_report(resources, service)
        response.headers["Cache-Control"] = "no-store"
        if report.status is Check.DOWN:
            response.status_code = 503
        return report

    api.include_router(router)
    if service == "core-api":
        api.include_router(router, prefix="/api/v1", include_in_schema=False)
    return api
