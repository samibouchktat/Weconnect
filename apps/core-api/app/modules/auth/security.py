from datetime import UTC, datetime, timedelta
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher, Type, exceptions
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.concurrency import run_in_threadpool

ACCESS_LIFETIME = timedelta(minutes=15)
REFRESH_LIFETIME = timedelta(days=7)
ISSUER = "weconnect"
AUDIENCE = "weconnect-core"
password_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1, type=Type.ID)


class SecuritySettings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    jwt_secret: SecretStr = Field(min_length=32)
    app_origin: str = "http://127.0.0.1:18080"
    dev_frontend_origin: str | None = None
    session_cookie_secure: bool = True

    @field_validator("jwt_secret")
    @classmethod
    def ensure_key_size(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode()) < 32:
            raise ValueError("La clé de signature doit contenir au moins 32 octets.")
        return value

    @field_validator("app_origin", "dev_frontend_origin")
    @classmethod
    def validate_origin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        url = urlsplit(value)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username is not None
            or url.path
            or url.query
            or url.fragment
        ):
            raise ValueError("Une origine doit contenir le schéma et l’autorité.")
        return value


async def hash_password(password: SecretStr) -> str:
    return await run_in_threadpool(password_hasher.hash, password.get_secret_value())


async def verify_password(encoded: str, password: SecretStr) -> bool:
    try:
        return await run_in_threadpool(password_hasher.verify, encoded, password.get_secret_value())
    except (exceptions.VerificationError, exceptions.InvalidHashError):
        return False


def digest_token(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def access_token(settings: SecuritySettings, user_id: UUID, family_id: UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "sid": str(family_id),
            "jti": str(uuid4()),
            "iat": now,
            "exp": now + ACCESS_LIFETIME,
            "iss": ISSUER,
            "aud": AUDIENCE,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def decode_access(settings: SecuritySettings, token: str) -> dict:
    return jwt.decode(
        token,
        settings.jwt_secret.get_secret_value(),
        algorithms=["HS256"],
        issuer=ISSUER,
        audience=AUDIENCE,
        options={"require": ["sub", "sid", "iat", "exp", "iss", "aud", "jti"]},
    )


def read_access(settings: SecuritySettings, token: str) -> tuple[UUID, UUID]:
    claims = decode_access(settings, token)
    return UUID(claims["sub"]), UUID(claims["sid"])
