from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.session import DatabaseSession
from app.modules.auth.models import RefreshSession
from app.modules.auth.security import SecuritySettings, read_access
from app.modules.auth.sessions import lock_user
from app.modules.users.models import AccountStatus, Role, User

bearer = HTTPBearer(auto_error=False)


def security_settings(request: Request) -> SecuritySettings:
    return request.app.state.security_settings


SecurityConfig = Annotated[SecuritySettings, Depends(security_settings)]


def unauthorized(message: str = "Session non valide.") -> HTTPException:
    return HTTPException(401, message, headers={"WWW-Authenticate": "Bearer"})


async def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: DatabaseSession,
    settings: SecurityConfig,
) -> User:
    if credentials is None or len(credentials.credentials) > 4096:
        raise unauthorized()
    try:
        user_id, family_id = read_access(settings, credentials.credentials)
    except (InvalidTokenError, ValueError, TypeError, AttributeError):
        raise unauthorized() from None

    user = (
        await db.get(User, user_id)
        if request.method in {"GET", "HEAD"}
        else await lock_user(db, user_id)
    )
    if user is None or user.status != AccountStatus.ACTIVE:
        raise unauthorized()
    if not await session_active(db, user_id, family_id):
        raise unauthorized()
    return user


async def session_active(db: AsyncSession, user_id: UUID, family_id: UUID) -> bool:
    active = await db.scalar(
        select(RefreshSession.id).where(
            RefreshSession.user_id == user_id,
            RefreshSession.family_id == family_id,
            RefreshSession.expires_at > datetime.now(UTC),
            RefreshSession.used_at.is_(None),
            RefreshSession.revoked_at.is_(None),
        )
    )
    return active is not None


CurrentUser = Annotated[User, Depends(current_user)]


def admin_user(actor: CurrentUser) -> User:
    if actor.role != Role.ADMIN:
        raise HTTPException(403, "Droits administrateur requis.")
    return actor


AdminUser = Annotated[User, Depends(admin_user)]


def require_same_origin(request: Request, settings: SecurityConfig) -> None:
    allowed = {settings.app_origin}
    if settings.dev_frontend_origin:
        allowed.add(settings.dev_frontend_origin)
    if request.headers.get("origin") not in allowed:
        raise HTTPException(403, "Origine de la requête refusée.")
