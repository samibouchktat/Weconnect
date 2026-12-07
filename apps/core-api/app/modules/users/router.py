from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.core.session import DatabaseSession
from app.modules.audit import record_audit
from app.modules.auth.dependencies import AdminUser
from app.modules.auth.security import hash_password
from app.modules.auth.sessions import lock_user, revoke_sessions
from app.modules.rules.service import pause_owner
from app.modules.users.models import AccountStatus, Role, User
from app.modules.users.schemas import ClientCreate, ClientPatch, UserView

router = APIRouter(prefix="/users", tags=["Administration des comptes"])


@router.get("")
async def search_clients(
    db: DatabaseSession,
    _admin: AdminUser,
    q: Annotated[str, Query(max_length=100)] = "",
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[UserView]:
    statement = select(User).where(User.role == Role.CLIENT)
    if phrase := q.strip():
        statement = statement.where(
            or_(
                User.email.icontains(phrase, autoescape=True),
                User.first_name.icontains(phrase, autoescape=True),
                User.last_name.icontains(phrase, autoescape=True),
            )
        )
    users = await db.scalars(statement.order_by(User.email, User.id).offset(offset).limit(limit))
    return [UserView.model_validate(user) for user in users]


@router.post("", status_code=201, responses={409: {}})
async def create_client(payload: ClientCreate, db: DatabaseSession, _admin: AdminUser) -> UserView:
    user = User(
        email=payload.email,
        email_verified=payload.email_verified,
        first_name=payload.first_name,
        last_name=payload.last_name,
        password_hash=await hash_password(payload.password),
        role=Role.CLIENT,
        status=AccountStatus.ACTIVE,
    )
    db.add(user)
    try:
        await db.flush()
        record_audit(
            db,
            actor_id=_admin.id,
            action="user.created",
            subject="user",
            resource_id=user.id,
        )
        await db.commit()
    except IntegrityError:
        raise HTTPException(409, "Cette adresse e-mail est déjà utilisée.") from None
    return UserView.model_validate(user)


@router.patch("/{user_id}", responses={404: {}, 409: {}})
async def edit_client(
    user_id: UUID, payload: ClientPatch, db: DatabaseSession, _admin: AdminUser
) -> UserView:
    user = await lock_user(db, user_id)
    if user is None or user.role != Role.CLIENT:
        raise HTTPException(404, "Compte client introuvable.")
    updates = payload.model_dump(exclude_unset=True)
    status_changed = "status" in updates and updates["status"] != user.status
    email_changed = "email" in updates and updates["email"] != user.email
    if updates.get("status") == AccountStatus.SUSPENDED or email_changed:
        await revoke_sessions(db, user.id)
    if email_changed and "email_verified" not in updates:
        user.email_verified = False
    if updates.get("status") == AccountStatus.SUSPENDED:
        await pause_owner(db, user.id)
    for field, value in updates.items():
        setattr(user, field, value)
    if updates:
        action = "user.updated"
        if status_changed:
            action = (
                "user.suspended" if user.status == AccountStatus.SUSPENDED else "user.reactivated"
            )
        record_audit(db, actor_id=_admin.id, action=action, subject="user", resource_id=user.id)
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(409, "Cette adresse e-mail est déjà utilisée.") from None
    return UserView.model_validate(user)
