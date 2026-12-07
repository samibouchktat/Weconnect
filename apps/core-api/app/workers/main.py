import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.core.health import create_service
from app.core.settings import Settings
from app.workers.commands import consume as consume_commands
from app.workers.notifications import consume as consume_notifications
from app.workers.outbox import relay_loop
from app.workers.rules import consume as consume_rules
from app.workers.telemetry import consume


def create_app() -> FastAPI:
    settings = Settings()
    app = create_service("core-worker", settings=settings)
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        async with original_lifespan(application):
            resources = application.state.resources
            tasks = [
                asyncio.create_task(relay_loop(resources.database, resources.redis)),
                asyncio.create_task(consume(resources.database, resources.redis)),
                asyncio.create_task(consume_commands(resources.database, resources.redis)),
                asyncio.create_task(consume_rules(resources.database, resources.redis)),
                asyncio.create_task(
                    consume_notifications(resources.database, settings, resources.redis)
                ),
            ]
            try:
                yield
            finally:
                for task in tasks:
                    task.cancel()
                for task in tasks:
                    with suppress(asyncio.CancelledError):
                        await task

    app.router.lifespan_context = lifespan
    return app
