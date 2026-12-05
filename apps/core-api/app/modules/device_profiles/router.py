from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select

from app.core.session import DatabaseSession
from app.modules.auth.dependencies import CurrentUser
from app.modules.device_profiles.models import (
    CommandDefinition,
    DeviceProfile,
    TelemetryDefinition,
    Visibility,
)
from app.modules.device_profiles.schemas import (
    ProfileCreate,
    ProfilePatch,
    ProfileRevision,
    ProfileView,
)
from app.modules.users.models import Role, User

router = APIRouter(prefix="/device-profiles", tags=["Profils d’équipements"])


def visibility_filter(actor: User):
    public = DeviceProfile.visibility == Visibility.PUBLIC
    return (
        public
        if actor.role == Role.ADMIN
        else or_(
            public,
            (DeviceProfile.visibility == Visibility.PRIVATE) & (DeviceProfile.owner_id == actor.id),
        )
    )


def editable_filter(actor: User):
    if actor.role == Role.ADMIN:
        return DeviceProfile.visibility == Visibility.PUBLIC
    return (DeviceProfile.visibility == Visibility.PRIVATE) & (DeviceProfile.owner_id == actor.id)


def missing_profile() -> HTTPException:
    return HTTPException(404, "Profil introuvable.")


async def editable_profile(profile_id: UUID, actor: User, db: DatabaseSession) -> DeviceProfile:
    statement = select(DeviceProfile).where(DeviceProfile.id == profile_id, editable_filter(actor))
    family_id = await db.scalar(
        select(DeviceProfile.family_id).where(
            DeviceProfile.id == profile_id, editable_filter(actor)
        )
    )
    if family_id is None:
        raise missing_profile()
    # Every mutation within this family locks the root row before reading the revision.
    await db.scalar(select(DeviceProfile.id).where(DeviceProfile.id == family_id).with_for_update())
    profile = await db.scalar(statement)
    if profile is None:
        raise missing_profile()
    return profile


def build_revision(
    payload: ProfileRevision,
    actor: User,
    visibility: str,
    family_id: UUID | None,
    version: int,
) -> DeviceProfile:
    profile_id = uuid4()
    return DeviceProfile(
        id=profile_id,
        family_id=family_id or profile_id,
        owner_id=actor.id if visibility == Visibility.PRIVATE else None,
        created_by=actor.id,
        visibility=visibility,
        version=version,
        name=payload.name,
        description=payload.description,
        telemetry=[
            TelemetryDefinition(**item.model_dump(mode="json")) for item in payload.telemetry
        ],
        commands=[CommandDefinition(**item.model_dump(mode="json")) for item in payload.commands],
    )


@router.get("")
async def list_profiles(
    actor: CurrentUser,
    db: DatabaseSession,
    q: Annotated[str, Query(max_length=120)] = "",
    family_id: UUID | None = None,
    include_archived: bool = False,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[ProfileView]:
    statement = select(DeviceProfile).where(visibility_filter(actor))
    if not include_archived:
        statement = statement.where(DeviceProfile.archived_at.is_(None))
    if family_id is not None:
        statement = statement.where(DeviceProfile.family_id == family_id)
    if phrase := q.strip():
        statement = statement.where(DeviceProfile.name.icontains(phrase, autoescape=True))
    records = await db.scalars(
        statement.order_by(DeviceProfile.name, DeviceProfile.version.desc(), DeviceProfile.id)
        .offset(offset)
        .limit(limit)
    )
    return [ProfileView.model_validate(record) for record in records]


@router.post("", status_code=201, responses={403: {}})
async def create_profile(
    payload: ProfileCreate,
    actor: CurrentUser,
    db: DatabaseSession,
) -> ProfileView:
    allowed = Visibility.PUBLIC if actor.role == Role.ADMIN else Visibility.PRIVATE
    if payload.visibility != allowed:
        raise HTTPException(403, "Visibilité interdite pour ce rôle.")
    profile = build_revision(payload, actor, allowed, None, 1)
    db.add(profile)
    await db.commit()
    return ProfileView.model_validate(profile)


@router.get("/{profile_id}", responses={404: {}})
async def get_profile(profile_id: UUID, actor: CurrentUser, db: DatabaseSession) -> ProfileView:
    profile = await db.scalar(
        select(DeviceProfile).where(
            DeviceProfile.id == profile_id,
            visibility_filter(actor),
        )
    )
    if profile is None:
        raise missing_profile()
    return ProfileView.model_validate(profile)


@router.patch("/{profile_id}", responses={404: {}, 409: {}})
async def edit_profile(
    profile_id: UUID,
    payload: ProfilePatch,
    actor: CurrentUser,
    db: DatabaseSession,
) -> ProfileView:
    profile = await editable_profile(profile_id, actor, db)
    if profile.archived_at is not None:
        raise HTTPException(409, "Le profil est archivé.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    await db.commit()
    return ProfileView.model_validate(profile)


@router.post("/{profile_id}/versions", status_code=201, responses={404: {}, 409: {}})
async def new_revision(
    profile_id: UUID,
    payload: ProfileRevision,
    actor: CurrentUser,
    db: DatabaseSession,
) -> ProfileView:
    previous = await editable_profile(profile_id, actor, db)
    if previous.archived_at is not None:
        raise HTTPException(409, "Le profil est archivé.")
    latest = await db.scalar(
        select(func.max(DeviceProfile.version)).where(
            DeviceProfile.family_id == previous.family_id,
        )
    )
    if latest != previous.version:
        raise HTTPException(409, "Créez la version depuis la révision la plus récente.")
    profile = build_revision(payload, actor, previous.visibility, previous.family_id, latest + 1)
    db.add(profile)
    await db.commit()
    return ProfileView.model_validate(profile)


@router.delete("/{profile_id}", status_code=204, responses={404: {}})
async def archive_profile(profile_id: UUID, actor: CurrentUser, db: DatabaseSession) -> None:
    profile = await editable_profile(profile_id, actor, db)
    if profile.archived_at is None:
        profile.archived_at = datetime.now(UTC)
        await db.commit()
