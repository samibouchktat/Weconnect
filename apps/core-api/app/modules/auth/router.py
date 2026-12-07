from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import UUID4, BaseModel, SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.session import DatabaseSession
from app.modules.audit import record_audit
from app.modules.auth.dependencies import (
    CurrentUser,
    SecurityConfig,
    require_same_origin,
    unauthorized,
)
from app.modules.auth.rate_limit import limit_credentials
from app.modules.auth.security import ACCESS_LIFETIME, access_token, hash_password, verify_password
from app.modules.auth.sessions import lock_session, new_session, revoke_sessions, utc
from app.modules.users.models import AccountStatus, User
from app.modules.users.schemas import (
    CurrentPassword,
    Email,
    InputModel,
    NewPassword,
    OwnProfilePatch,
    UserView,
)

router = APIRouter(prefix="/auth", tags=["Identité"])
COOKIE = "weconnect_refresh"
COOKIE_PATH = "/api/v1/auth"
SessionScope = Annotated[UUID4 | None, Header(alias="X-WEConnect-Session")]
browser_write = [Depends(require_same_origin)]


class Login(InputModel):
    email: Email
    password: CurrentPassword


class PasswordChange(InputModel):
    current_password: CurrentPassword
    new_password: NewPassword


class AccessResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = int(ACCESS_LIFETIME.total_seconds())
    user: UserView


def cookie_name(scope: UUID4 | None) -> str:
    return f"{COOKIE}_{scope.hex}" if scope else COOKIE


def set_refresh_cookie(
    response: Response,
    settings: SecurityConfig,
    token: str,
    expires_at: datetime,
    scope: UUID4 | None,
) -> None:
    response.set_cookie(
        cookie_name(scope),
        token,
        max_age=max(0, int((utc(expires_at) - datetime.now(UTC)).total_seconds())),
        path=COOKIE_PATH,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="strict",
    )


def clear_refresh_cookie(
    response: Response,
    settings: SecurityConfig,
    scope: UUID4 | None,
) -> None:
    response.delete_cookie(
        cookie_name(scope),
        path=COOKIE_PATH,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="strict",
    )


@router.post("/login", dependencies=browser_write, responses={401: {}, 403: {}, 429: {}})
async def login(
    payload: Login,
    request: Request,
    response: Response,
    db: DatabaseSession,
    settings: SecurityConfig,
    scope: SessionScope = None,
) -> AccessResponse:
    await limit_credentials(request, payload.email)
    user = await db.scalar(select(User).where(User.email == payload.email).with_for_update())
    encoded = user.password_hash if user else request.app.state.dummy_password_hash
    valid = await verify_password(encoded, payload.password)
    if user is None or not valid or user.status != AccountStatus.ACTIVE:
        raise unauthorized("Adresse e-mail ou mot de passe incorrect.")
    raw_token, session = new_session(db, user.id)
    record_audit(db, actor_id=user.id, action="auth.login", subject="user", resource_id=user.id)
    await db.commit()
    set_refresh_cookie(response, settings, raw_token, session.expires_at, scope)
    return AccessResponse(
        access_token=access_token(settings, user.id, session.family_id),
        user=UserView.model_validate(user),
    )


@router.post("/refresh", dependencies=browser_write, responses={401: {}, 403: {}})
async def refresh(
    request: Request,
    response: Response,
    db: DatabaseSession,
    settings: SecurityConfig,
    scope: SessionScope = None,
) -> AccessResponse:
    locked = await lock_session(db, request.cookies.get(cookie_name(scope)))
    now = datetime.now(UTC)
    if locked is None:
        raise unauthorized()
    user, previous = locked
    if (
        user.status != AccountStatus.ACTIVE
        or previous.revoked_at is not None
        or utc(previous.expires_at) <= now
    ):
        raise unauthorized()
    if previous.used_at is not None:
        await revoke_sessions(db, user.id, previous.family_id)
        record_audit(
            db,
            actor_id=user.id,
            action="auth.refresh.replay",
            subject="user",
            resource_id=user.id,
            result="DENIED",
        )
        await db.commit()
        raise unauthorized()
    previous.used_at = now
    await db.flush()
    raw_token, session = new_session(db, user.id, previous)
    await db.commit()
    set_refresh_cookie(response, settings, raw_token, session.expires_at, scope)
    return AccessResponse(
        access_token=access_token(settings, user.id, session.family_id),
        user=UserView.model_validate(user),
    )


@router.post("/logout", status_code=204, dependencies=browser_write, responses={403: {}})
async def logout(
    request: Request,
    response: Response,
    db: DatabaseSession,
    settings: SecurityConfig,
    scope: SessionScope = None,
) -> None:
    locked = await lock_session(db, request.cookies.get(cookie_name(scope)))
    if locked is not None:
        user, session = locked
        await revoke_sessions(db, user.id, session.family_id)
        record_audit(
            db, actor_id=user.id, action="auth.logout", subject="user", resource_id=user.id
        )
        await db.commit()
    clear_refresh_cookie(response, settings, scope)


@router.get("/me")
async def get_me(actor: CurrentUser) -> UserView:
    return UserView.model_validate(actor)


async def confirm_password(
    request: Request,
    actor: User,
    password: SecretStr,
    category: str,
) -> None:
    await limit_credentials(request, str(actor.id), category)
    if not await verify_password(actor.password_hash, password):
        raise HTTPException(400, "Mot de passe actuel incorrect.")


@router.patch("/me", responses={400: {}, 409: {}})
async def patch_me(
    actor: CurrentUser,
    payload: OwnProfilePatch,
    request: Request,
    response: Response,
    db: DatabaseSession,
    settings: SecurityConfig,
    scope: SessionScope = None,
) -> UserView:
    values = payload.model_dump(exclude_unset=True, exclude={"current_password"})
    email_changed = "email" in values and values["email"] != actor.email
    if email_changed and payload.current_password is not None:
        await confirm_password(request, actor, payload.current_password, "change-email")
        actor.email_verified = False
        await revoke_sessions(db, actor.id)
        record_audit(
            db, actor_id=actor.id, action="auth.email.changed", subject="user", resource_id=actor.id
        )
    for field, value in values.items():
        setattr(actor, field, value)
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(409, "Cette adresse e-mail est déjà utilisée.") from None
    if email_changed:
        clear_refresh_cookie(response, settings, scope)
    return UserView.model_validate(actor)


@router.post("/change-password", status_code=204, responses={400: {}, 429: {}})
async def change_password(
    payload: PasswordChange,
    request: Request,
    response: Response,
    actor: CurrentUser,
    db: DatabaseSession,
    settings: SecurityConfig,
    scope: SessionScope = None,
) -> None:
    await confirm_password(request, actor, payload.current_password, "change-password")
    if payload.current_password.get_secret_value() == payload.new_password.get_secret_value():
        raise HTTPException(400, "Choisissez un nouveau mot de passe différent.")
    actor.password_hash = await hash_password(payload.new_password)
    await revoke_sessions(db, actor.id)
    record_audit(
        db, actor_id=actor.id, action="auth.password.changed", subject="user", resource_id=actor.id
    )
    await db.commit()
    clear_refresh_cookie(response, settings, scope)
