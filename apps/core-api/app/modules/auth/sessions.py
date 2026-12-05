from datetime import UTC, datetime
from secrets import token_urlsafe
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import RefreshSession
from app.modules.auth.security import REFRESH_LIFETIME, digest_token
from app.modules.users.models import User


async def lock_user(db: AsyncSession, user_id: UUID) -> User | None:
    return await db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def new_session(
    db: AsyncSession, user_id: UUID, previous: RefreshSession | None = None
) -> tuple[str, RefreshSession]:
    raw_token = token_urlsafe(32)
    session = RefreshSession(
        family_id=previous.family_id if previous else uuid4(),
        user_id=user_id,
        token_hash=digest_token(raw_token),
        expires_at=previous.expires_at if previous else datetime.now(UTC) + REFRESH_LIFETIME,
    )
    db.add(session)
    return raw_token, session


async def lock_session(
    db: AsyncSession, raw_token: str | None
) -> tuple[User, RefreshSession] | None:
    if raw_token is None or len(raw_token) != 43:
        return None
    token_hash = digest_token(raw_token)
    user_id = await db.scalar(
        select(RefreshSession.user_id).where(RefreshSession.token_hash == token_hash)
    )
    if user_id is None:
        return None
    user = await lock_user(db, user_id)
    session = await db.scalar(select(RefreshSession).where(RefreshSession.token_hash == token_hash))
    if user is None or session is None:
        return None
    return user, session


async def revoke_sessions(db: AsyncSession, user_id: UUID, family_id: UUID | None = None) -> None:
    statement = update(RefreshSession).where(
        RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None)
    )
    if family_id is not None:
        statement = statement.where(RefreshSession.family_id == family_id)
    await db.execute(statement.values(revoked_at=datetime.now(UTC)))


def utc(value: datetime) -> datetime:
    # PostgreSQL returns aware timestamps. SQLite-based tests expose naive UTC timestamps.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
