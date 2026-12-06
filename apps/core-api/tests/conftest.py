import asyncio
import os
from collections import Counter
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.database import Base
from app.core.session import database_session
from app.core.settings import Settings
from app.main import create_app
from app.modules.auth.security import SecuritySettings, hash_password
from app.modules.protocols.catalog import gateway_catalog_client
from app.modules.protocols.models import Protocol
from app.modules.protocols.planned import PLANNED_PROTOCOLS
from app.modules.users.models import AccountStatus, Role, User

ORIGIN = "http://127.0.0.1:18080"
PASSWORD = "local-test-passphrase-2026"
ADMIN = "admin@example.org"
CLIENT = "client-a@example.org"
OTHER = "client-b@example.org"


class TestRedis:
    __test__ = False

    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()

    def pipeline(self, *, transaction: bool):
        assert transaction is True
        return TestPipeline(self.counts)


class TestPipeline:
    __test__ = False

    def __init__(self, counts: Counter[str]) -> None:
        self.counts = counts
        self.operations = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        pass

    def incr(self, key):
        self.operations.append(("incr", key))
        return self

    def expire(self, key, window, *, nx):
        assert window == 60 and nx
        self.operations.append(("expire", key))
        return self

    async def execute(self):
        results = []
        for op, key in self.operations:
            if op == "incr":
                self.counts[key] += 1
                results.append(self.counts[key])
            else:
                results.append(True)
        return results


@pytest.fixture
def app_client(tmp_path):
    dsn = os.getenv("WE_CONNECT_TEST_DATABASE_URL")
    schema = "sprint_one_" + uuid4().hex
    admin_engine = create_async_engine(dsn) if dsn else None
    engine = (
        create_async_engine(dsn, connect_args={"server_settings": {"search_path": schema}})
        if dsn
        else create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'identity.db'}")
    )

    async def prepare():
        if admin_engine is not None:
            async with admin_engine.begin() as conn:
                await conn.execute(CreateSchema(schema))
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        password_hash = await hash_password(SecretStr(PASSWORD))
        async with AsyncSession(engine) as db, db.begin():
            db.add_all([Protocol(**record) for record in PLANNED_PROTOCOLS])
            for email, role in ((ADMIN, Role.ADMIN), (CLIENT, Role.CLIENT), (OTHER, Role.CLIENT)):
                db.add(
                    User(
                        email=email,
                        first_name=email.split("@")[0],
                        last_name="Example",
                        role=role,
                        status=AccountStatus.ACTIVE,
                        password_hash=password_hash,
                    )
                )
        await engine.dispose()
        if admin_engine is not None:
            await admin_engine.dispose()

    async def close():
        await engine.dispose()
        if admin_engine is not None:
            async with admin_engine.begin() as conn:
                await conn.execute(DropSchema(schema, cascade=True, if_exists=True))
            await admin_engine.dispose()

    async def database():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            yield db

    asyncio.run(prepare())
    core_settings = Settings(
        postgres_password="fixture-only",
        redis_password="fixture-only",
        service_token="service-test-token-with-at-least-32-bytes",
    )
    security = SecuritySettings(
        jwt_secret="test-signing-key-with-at-least-32-bytes", app_origin=ORIGIN
    )
    api = create_app(core_settings, security)
    api.dependency_overrides[database_session] = database

    async def empty_catalog():
        return {}

    api.dependency_overrides[gateway_catalog_client] = lambda: empty_catalog
    api.state.test_engine = engine
    try:
        with TestClient(api, base_url="https://testserver", headers={"Origin": ORIGIN}) as client:
            api.state.resources.redis = TestRedis()
            yield client
            client.portal.call(engine.dispose)
    finally:
        asyncio.run(close())


def login(client, email=CLIENT, password=PASSWORD):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response


def bearer(response):
    return {"Authorization": "Bearer " + response.json()["access_token"]}
