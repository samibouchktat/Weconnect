from datetime import UTC, datetime
from hmac import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, SecretStr
from sqlalchemy import select
from weconnect_contracts.service_access import trusted_service
from weconnect_contracts.telemetry import DeviceConfiguration

from app.core.session import DatabaseSession
from app.modules.auth.sessions import utc
from app.modules.device_credentials.models import DeviceCredential
from app.modules.device_credentials.service import fingerprint
from app.modules.devices.models import Device, DeviceStatus
from app.modules.devices.schemas import ProtocolId
from app.modules.protocols.models import Protocol
from app.modules.users.models import AccountStatus, Role, User
from app.modules.users.schemas import InputModel


def authenticate_service(request: Request) -> None:
    if not trusted_service(
        request.headers.get("Authorization"),
        request.app.state.service_token,
    ):
        raise HTTPException(401, "Service interne non authentifié.")


router = APIRouter(
    prefix="/internal/v1", dependencies=[Depends(authenticate_service)], include_in_schema=False
)


class DeviceAuthentication(InputModel):
    identifier: Annotated[str, Field(min_length=1, max_length=80)]
    secret: Annotated[SecretStr, Field(min_length=1, max_length=128)]
    protocol_id: ProtocolId


class DeviceAuthorization(InputModel):
    identifier: Annotated[str, Field(min_length=1, max_length=80)]
    device_id: UUID
    protocol_id: ProtocolId


def active_devices():
    return (
        select(Device)
        .join(User, Device.owner_id == User.id)
        .join(Protocol, Device.protocol_id == Protocol.id)
        .where(
            Device.archived_at.is_(None),
            Device.status != DeviceStatus.DISABLED,
            User.status == AccountStatus.ACTIVE,
            User.role == Role.CLIENT,
            Protocol.enabled.is_(True),
        )
    )


def configuration(device: Device) -> DeviceConfiguration:
    return DeviceConfiguration(
        device_id=device.id,
        profile_id=device.profile_id,
        protocol_id=device.protocol_id,
        protocol_config=device.protocol_config,
        connection_timeout=device.connection_timeout,
    )


@router.get("/devices/{device_id}/configuration")
async def device_configuration(device_id: UUID, db: DatabaseSession) -> DeviceConfiguration:
    device = await db.scalar(active_devices().where(Device.id == device_id))
    if device is None:
        raise HTTPException(404, "Configuration introuvable.")
    return configuration(device)


@router.post("/device-access/authorize", status_code=204)
async def authorize_credential(body: DeviceAuthorization, db: DatabaseSession) -> None:
    credential = await db.scalar(
        active_devices()
        .with_only_columns(DeviceCredential)
        .select_from(Device)
        .join(DeviceCredential, DeviceCredential.device_id == Device.id)
        .where(
            Device.id == body.device_id,
            Device.protocol_id == body.protocol_id,
            DeviceCredential.identifier == body.identifier,
            DeviceCredential.revoked_at.is_(None),
        )
    )
    if credential is None or (
        credential.expires_at is not None and utc(credential.expires_at) <= datetime.now(UTC)
    ):
        raise HTTPException(401, "Identifiants d’équipement invalides.")


@router.post("/device-access/verify")
async def verify_credential(body: DeviceAuthentication, db: DatabaseSession) -> DeviceConfiguration:
    row = (
        await db.execute(
            active_devices()
            .add_columns(DeviceCredential)
            .join(DeviceCredential, DeviceCredential.device_id == Device.id)
            .where(
                Device.protocol_id == body.protocol_id,
                DeviceCredential.identifier == body.identifier,
                DeviceCredential.revoked_at.is_(None),
            )
        )
    ).one_or_none()
    provided = fingerprint(body.secret.get_secret_value())
    expected = row[1].secret_hash if row is not None else "0" * 64
    matches = compare_digest(provided, expected)
    if row is None or not matches:
        raise HTTPException(401, "Identifiants d’équipement invalides.")
    device, credential = row
    if credential.expires_at and utc(credential.expires_at) <= datetime.now(UTC):
        raise HTTPException(401, "Identifiants d’équipement invalides.")
    return configuration(device)
