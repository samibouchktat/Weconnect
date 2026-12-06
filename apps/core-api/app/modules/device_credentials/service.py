from datetime import datetime
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.device_credentials.models import DeviceCredential
from app.modules.devices.schemas import CredentialIssued

CREDENTIAL_KIND = "DEVICE_TOKEN"


def fingerprint(secret: str) -> str:
    return sha256(secret.encode()).hexdigest()


def issue_credential(db: AsyncSession, device_id: UUID) -> CredentialIssued:
    identifier = "dev_" + token_urlsafe(18)
    secret = token_urlsafe(32)
    db.add(
        DeviceCredential(
            device_id=device_id,
            identifier=identifier,
            secret_hash=fingerprint(secret),
            kind=CREDENTIAL_KIND,
        )
    )
    return CredentialIssued(
        identifier=identifier,
        secret=secret,
        kind=CREDENTIAL_KIND,
        expires_at=None,
    )


async def revoke_credentials(db: AsyncSession, device_id: UUID, now: datetime) -> None:
    await db.execute(
        update(DeviceCredential)
        .where(DeviceCredential.device_id == device_id, DeviceCredential.revoked_at.is_(None))
        .values(revoked_at=now)
    )
