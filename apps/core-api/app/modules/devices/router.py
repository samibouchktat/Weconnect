from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import case, func, select

from app.core.session import DatabaseSession
from app.modules.auth.dependencies import AdminUser, CurrentUser
from app.modules.auth.sessions import lock_user
from app.modules.device_credentials.service import issue_credential, revoke_credentials
from app.modules.devices.models import Device, DeviceStatus
from app.modules.devices.schemas import (
    CredentialIssued,
    DeviceCreate,
    DevicePage,
    DevicePatch,
    DeviceRegistered,
    DeviceView,
    InventoryDevice,
    InventoryPage,
    ProtocolId,
)
from app.modules.devices.service import (
    checked_configuration,
    effective_status,
    owned_device,
    record_change,
)
from app.modules.protocols.catalog import GatewayCatalogClient, protocol_view
from app.modules.protocols.models import Protocol
from app.modules.rules.service import disable_referencing
from app.modules.users.models import Role, User

router = APIRouter(tags=["Équipements"])


def client_actor(actor: CurrentUser) -> User:
    if actor.role != Role.CLIENT:
        raise HTTPException(403, "Cette action requiert un compte client.")
    return actor


ClientUser = Annotated[User, Depends(client_actor)]


class DeviceFilters:
    def __init__(
        self,
        q: Annotated[str, Query(max_length=120)] = "",
        status: DeviceStatus | None = None,
        protocol_id: ProtocolId | None = None,
        include_archived: bool = False,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ):
        self.q = q.strip()
        self.status = status
        self.protocol_id = protocol_id
        self.include_archived = include_archived
        self.offset = offset
        self.limit = limit


Filters = Annotated[DeviceFilters, Depends()]


async def search(db: DatabaseSession, filters: Filters, owner_id: UUID | None, now: datetime):
    status = case(
        (Device.status == DeviceStatus.DISABLED, DeviceStatus.DISABLED),
        (Device.last_seen_at.is_(None), DeviceStatus.PENDING),
        (Device.offline_at <= now, DeviceStatus.OFFLINE),
        else_=DeviceStatus.ONLINE,
    )
    clauses = []
    if owner_id is not None:
        clauses.append(Device.owner_id == owner_id)
    if not filters.include_archived:
        clauses.append(Device.archived_at.is_(None))
    if filters.q:
        clauses.append(Device.name.icontains(filters.q, autoescape=True))
    if filters.protocol_id:
        clauses.append(Device.protocol_id == filters.protocol_id)
    counts = await db.execute(
        select(status, func.count(Device.id)).where(*clauses).group_by(status)
    )
    statuses = {member: 0 for member in DeviceStatus}
    statuses.update({DeviceStatus(key): count for key, count in counts})
    total = statuses[filters.status] if filters.status else sum(statuses.values())
    if filters.status:
        clauses.append(status == filters.status)
    items = await db.scalars(
        select(Device)
        .where(*clauses)
        .order_by(Device.created_at.desc(), Device.id)
        .offset(filters.offset)
        .limit(filters.limit)
    )
    return items, total, statuses


def view(device: Device, now: datetime) -> DeviceView:
    return DeviceView.model_validate(device).model_copy(
        update={"status": effective_status(device, now)}
    )


@router.get("/devices")
async def list_devices(db: DatabaseSession, actor: ClientUser, filters: Filters) -> DevicePage:
    now = datetime.now(UTC)
    items, total, statuses = await search(db, filters, actor.id, now)
    return DevicePage(items=[view(item, now) for item in items], total=total, statuses=statuses)


@router.get("/admin/devices")
async def admin_inventory(
    db: DatabaseSession,
    _actor: AdminUser,
    filters: Filters,
    owner_id: UUID | None = None,
) -> InventoryPage:
    now = datetime.now(UTC)
    items, total, statuses = await search(db, filters, owner_id, now)
    return InventoryPage(
        items=[
            InventoryDevice.model_validate(item).model_copy(
                update={"status": effective_status(item, now)}
            )
            for item in items
        ],
        total=total,
        statuses=statuses,
    )


async def credentials_available(
    db: DatabaseSession, gateway: GatewayCatalogClient, device: Device
) -> bool:
    protocol = await db.get(Protocol, device.protocol_id)
    return (
        device.status != DeviceStatus.DISABLED
        and protocol is not None
        and protocol.enabled
        and protocol_view(protocol, await gateway()).available
    )


@router.post("/devices", status_code=201, responses={404: {}, 409: {}})
async def create_device(
    body: DeviceCreate,
    response: Response,
    gateway: GatewayCatalogClient,
    db: DatabaseSession,
    actor: ClientUser,
) -> DeviceRegistered:
    config = await checked_configuration(
        db, actor.id, body.profile_id, body.protocol_id, body.protocol_config
    )
    now = datetime.now(UTC)
    device = Device(
        **body.model_dump(exclude={"protocol_config"}, mode="python"),
        id=uuid4(),
        owner_id=actor.id,
        protocol_config=config,
        status=DeviceStatus.PENDING,
        created_at=now,
        updated_at=now,
    )
    db.add(device)
    await db.flush()
    credential = issue_credential(db, device.id)
    record_change(db, device, actor.id, "device.created", now)
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    credential.usable = await credentials_available(db, gateway, device)
    return DeviceRegistered(device=view(device, now), credential=credential)


@router.get("/devices/{device_id}", responses={404: {}})
async def get_device(device_id: UUID, db: DatabaseSession, actor: ClientUser) -> DeviceView:
    return view(await owned_device(db, device_id, actor.id), datetime.now(UTC))


@router.patch("/devices/{device_id}", responses={404: {}, 409: {}})
async def update_device(
    device_id: UUID,
    body: DevicePatch,
    db: DatabaseSession,
    actor: ClientUser,
) -> DeviceView:
    device = await owned_device(db, device_id, actor.id, lock=True)
    if device.archived_at is not None:
        raise HTTPException(409, "Équipement archivé.")
    now = datetime.now(UTC)
    changes = body.model_dump(exclude_unset=True)
    new_protocol = changes.get("protocol_id", device.protocol_id)
    protocol_changed = new_protocol != device.protocol_id
    if changes.keys() & {"protocol_config", "protocol_id", "profile_id"}:
        changes["protocol_config"] = await checked_configuration(
            db,
            actor.id,
            changes.get("profile_id", device.profile_id),
            new_protocol,
            changes.get("protocol_config", {} if protocol_changed else device.protocol_config),
            existing_profile_id=device.profile_id,
        )
    if "enabled" in changes:
        enabled = changes.pop("enabled")
        if not enabled:
            changes["status"] = DeviceStatus.DISABLED
        elif device.status == DeviceStatus.DISABLED:
            changes["status"] = DeviceStatus.PENDING
            changes["last_seen_at"] = None
            changes["offline_at"] = None
    if protocol_changed:
        await revoke_credentials(db, device.id, now)
        changes.update(last_seen_at=None, offline_at=None)
        if changes.get("status", device.status) != DeviceStatus.DISABLED:
            changes["status"] = DeviceStatus.PENDING
    if (
        "connection_timeout" in changes
        and changes.get("last_seen_at", device.last_seen_at) is not None
    ):
        changes["offline_at"] = device.last_seen_at + timedelta(
            seconds=changes["connection_timeout"]
        )
    changes = {key: value for key, value in changes.items() if getattr(device, key) != value}
    if changes:
        for key, value in changes.items():
            setattr(device, key, value)
        device.updated_at = now
        record_change(db, device, actor.id, "device.config.updated", now)
        await db.commit()
    return view(device, now)


@router.delete("/devices/{device_id}", status_code=204, responses={404: {}})
async def archive_device(device_id: UUID, db: DatabaseSession, actor: ClientUser) -> None:
    await lock_user(db, actor.id)
    device = await owned_device(db, device_id, actor.id, lock=True)
    if device.archived_at is None:
        now = datetime.now(UTC)
        device.archived_at = device.updated_at = now
        device.status = DeviceStatus.DISABLED
        await revoke_credentials(db, device.id, now)
        await disable_referencing(db, device.id, actor.id)
        record_change(db, device, actor.id, "device.archived", now)
        await db.commit()


@router.post("/devices/{device_id}/credentials/rotate", responses={404: {}, 409: {}})
async def rotate_credential(
    device_id: UUID,
    response: Response,
    db: DatabaseSession,
    actor: ClientUser,
    gateway: GatewayCatalogClient,
) -> CredentialIssued:
    device = await owned_device(db, device_id, actor.id, lock=True)
    if device.archived_at is not None:
        raise HTTPException(409, "Équipement archivé.")
    now = datetime.now(UTC)
    await revoke_credentials(db, device.id, now)
    credential = issue_credential(db, device.id)
    device.updated_at = now
    record_change(db, device, actor.id, "device.credentials.rotated", now)
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    credential.usable = await credentials_available(db, gateway, device)
    return credential
