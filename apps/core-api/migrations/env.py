import asyncio

from alembic import context
from sqlalchemy import Connection

from app.core.database import Base, create_engine
from app.core.settings import Settings
from app.modules.audit import AuditLog  # noqa: F401
from app.modules.auth import models as auth_models  # noqa: F401 - register metadata
from app.modules.commands import models as command_models  # noqa: F401
from app.modules.dashboards import models as dashboard_models  # noqa: F401
from app.modules.device_credentials import models as credential_models  # noqa: F401
from app.modules.device_profiles import models as profile_models  # noqa: F401
from app.modules.devices import models as device_models  # noqa: F401
from app.modules.notifications import models as notification_models  # noqa: F401
from app.modules.outbox import OutboxEvent  # noqa: F401
from app.modules.protocols import models as protocol_models  # noqa: F401
from app.modules.rules import models as rule_models  # noqa: F401
from app.modules.telemetry import models as telemetry_models  # noqa: F401
from app.modules.users import models as user_models  # noqa: F401


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def online() -> None:
    engine = create_engine(Settings())
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(online())
