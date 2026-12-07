import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager, suppress

from fastapi import FastAPI, Request, Response
from httpx2 import AsyncClient
from redis.asyncio import Redis
from weconnect_contracts.health import Check, HealthReport
from weconnect_protocol_sdk import GatewayContext

from app.catalog import router as catalog_router
from app.commands import CommandQueue, consume
from app.core_registry import CoreRegistry
from app.registry import ProtocolRegistry
from app.settings import Settings
from app.streams import EventPublisher

logger = logging.getLogger(__name__)
SERVICE = "protocol-gateway"


async def probe(name: str, check: Callable[[], Awaitable[bool]]) -> tuple[str, Check]:
    try:
        async with asyncio.timeout(3):
            return name, Check.UP if await check() else Check.DOWN
    except Exception:
        logger.warning("dependency_probe_failed service=%s dependency=%s", SERVICE, name)
        return name, Check.DOWN


def create_app(
    settings: Settings | None = None, registry: ProtocolRegistry | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        config = settings or Settings()
        protocols = registry if registry is not None else ProtocolRegistry.discover()
        async with AsyncExitStack() as stack:
            redis = Redis(
                host=config.redis_host,
                port=config.redis_port,
                password=config.redis_password.get_secret_value(),
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            stack.push_async_callback(redis.aclose)
            app.state.redis = redis
            app.state.registry = protocols
            app.state.service_token = config.service_token
            app.state.adapters = protocols.adapters()
            client = await stack.enter_async_context(
                AsyncClient(base_url="http://core-api:8000", timeout=3, trust_env=False)
            )
            core = CoreRegistry(client, config.service_token)
            context = GatewayContext(
                publish=EventPublisher(redis).publish,
                verify_device=core.verify,
                device_configuration=core.configuration,
                mount_http=app.include_router,
                command_delivery=core.delivery,
                command_ack_allowed=core.command_ack_allowed,
                pending_commands=CommandQueue(redis),
            )
            for adapter in app.state.adapters:
                stack.push_async_callback(adapter.stop)
                async with asyncio.timeout(10):
                    await adapter.start(context)
            if any("commands" in adapter.capabilities for adapter in app.state.adapters):
                publications = asyncio.create_task(consume(redis, protocols, core))
                try:
                    yield
                finally:
                    publications.cancel()
                    with suppress(asyncio.CancelledError):
                        await publications
            else:
                yield

    api = FastAPI(
        title="WEConnect Protocol Gateway",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @api.get("/health/live", response_model=HealthReport)
    async def live(response: Response) -> HealthReport:
        response.headers["Cache-Control"] = "no-store"
        return HealthReport(service=SERVICE, status=Check.UP)

    @api.get(
        "/health/ready",
        response_model=HealthReport,
        responses={503: {"model": HealthReport, "description": "Dependency unavailable"}},
    )
    async def ready(request: Request, response: Response) -> HealthReport:
        checks = await asyncio.gather(
            probe("redis", request.app.state.redis.ping),
            *(
                probe(f"adapter:{adapter.protocol_id}", adapter.health_check)
                for adapter in request.app.state.adapters
            ),
        )
        report = HealthReport.from_checks(SERVICE, dict(checks))
        response.headers["Cache-Control"] = "no-store"
        if report.status is Check.DOWN:
            response.status_code = 503
        return report

    api.include_router(catalog_router)
    return api
