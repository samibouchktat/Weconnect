import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.core.health import create_service
from app.workers.outbox import relay_loop


def create_app() -> FastAPI:
    app = create_service("core-worker")
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        async with original_lifespan(application):
            resources = application.state.resources
            relay = asyncio.create_task(relay_loop(resources.database, resources.redis))
            try:
                yield
            finally:
                relay.cancel()
                with suppress(asyncio.CancelledError):
                    await relay

    app.router.lifespan_context = lifespan
    return app
