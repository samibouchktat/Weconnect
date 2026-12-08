from secrets import token_urlsafe

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.health import create_service
from app.core.settings import Settings
from app.modules.auth.router import router as auth_router
from app.modules.auth.security import SecuritySettings, password_hasher
from app.modules.commands.router import internal as commands_internal
from app.modules.commands.router import router as commands_router
from app.modules.dashboards.router import router as dashboards_router
from app.modules.device_credentials.router import router as device_access_router
from app.modules.device_profiles.router import router as profiles_router
from app.modules.devices.router import router as devices_router
from app.modules.notifications.router import router as notifications_router
from app.modules.operations import router as operations_router
from app.modules.protocols.router import router as protocols_router
from app.modules.rules.router import router as rules_router
from app.modules.supervision import router as supervision_router
from app.modules.telemetry.router import router as telemetry_router
from app.modules.users.router import router as users_router
from app.realtime.telemetry import router as realtime_router


def create_app(
    settings: Settings | None = None, security: SecuritySettings | None = None
) -> FastAPI:
    configuration = settings or Settings()
    app = create_service("core-api", settings=configuration)
    app.state.service_token = configuration.service_token
    app.version = "0.8.0"
    app.state.security_settings = security or SecuritySettings()
    app.state.dummy_password_hash = password_hasher.hash(token_urlsafe(32))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.middleware("http")
    async def prevent_private_caching(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(
            (
                "/api/v1/auth",
                "/api/v1/users",
                "/api/v1/device-profiles",
                "/api/v1/admin",
                "/api/v1/devices",
                "/api/v1/commands",
                "/api/v1/dashboards",
                "/api/v1/rules",
                "/api/v1/notifications",
                "/api/v1/protocols",
                "/internal/",
                "/api/v1/openapi.json",
                "/api/v1/ws-ticket",
            )
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    for router in (
        auth_router,
        users_router,
        profiles_router,
        supervision_router,
        devices_router,
        protocols_router,
        telemetry_router,
        commands_router,
        dashboards_router,
        rules_router,
        notifications_router,
        operations_router,
    ):
        app.include_router(router, prefix="/api/v1")
    app.include_router(device_access_router)
    app.include_router(commands_internal)
    app.include_router(realtime_router)
    return app
