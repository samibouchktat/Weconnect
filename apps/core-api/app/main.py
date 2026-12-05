from secrets import token_urlsafe

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.health import create_service
from app.core.settings import Settings
from app.modules.auth.router import router as auth_router
from app.modules.auth.security import SecuritySettings, password_hasher
from app.modules.device_profiles.router import router as profiles_router
from app.modules.users.router import router as users_router


def create_app(
    settings: Settings | None = None, security: SecuritySettings | None = None
) -> FastAPI:
    app = create_service("core-api", settings=settings)
    app.version = "0.2.0"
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
            ("/api/v1/auth", "/api/v1/users", "/api/v1/device-profiles")
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    for router in (auth_router, users_router, profiles_router):
        app.include_router(router, prefix="/api/v1")
    return app
