"""Add the device registry, audit and durable synchronization."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_device_management"
down_revision = "0002_identity_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox_events")),
    )
    op.create_index(
        "ix_outbox_events_due", "outbox_events", ["published_at", "next_attempt_at"], unique=False
    )
    op.create_table(
        "protocol_settings",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=True),
        sa.Column("configuration_schema", postgresql.JSONB(), nullable=False),
        sa.Column("capabilities", postgresql.JSONB(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_protocol_settings")),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("resource_id", sa.String(length=80), nullable=True),
        sa.Column("result", sa.String(length=12), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_audit_logs_actor_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(op.f("ix_audit_logs_actor_id"), "audit_logs", ["actor_id"], unique=False)
    op.create_index(
        op.f("ix_audit_logs_correlation_id"), "audit_logs", ["correlation_id"], unique=False
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("protocol_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column("protocol_config", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("offline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("connection_timeout", sa.Integer(), nullable=False),
        sa.Column("location", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING', 'ONLINE', 'OFFLINE', 'DISABLED')", name=op.f("ck_devices_status")
        ),
        sa.CheckConstraint(
            "connection_timeout BETWEEN 10 AND 86400", name=op.f("ck_devices_connection_timeout")
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name=op.f("fk_devices_owner_id_users")),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["device_profiles.id"],
            name=op.f("fk_devices_profile_id_device_profiles"),
        ),
        sa.ForeignKeyConstraint(
            ["protocol_id"],
            ["protocol_settings.id"],
            name=op.f("fk_devices_protocol_id_protocol_settings"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_devices")),
    )
    op.create_index(op.f("ix_devices_owner_id"), "devices", ["owner_id"], unique=False)
    op.create_index(op.f("ix_devices_profile_id"), "devices", ["profile_id"], unique=False)
    op.create_index(op.f("ix_devices_protocol_id"), "devices", ["protocol_id"], unique=False)
    op.create_table(
        "device_credentials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("identifier", sa.String(length=80), nullable=False),
        sa.Column("secret_hash", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.id"], name=op.f("fk_device_credentials_device_id_devices")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_credentials")),
        sa.UniqueConstraint("identifier", name=op.f("uq_device_credentials_identifier")),
    )
    op.create_index(
        op.f("ix_device_credentials_device_id"), "device_credentials", ["device_id"], unique=False
    )
    op.create_index(
        "uq_device_credentials_active_device",
        "device_credentials",
        ["device_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
        sqlite_where=sa.text("revoked_at IS NULL"),
    )
    op.execute("""
        INSERT INTO protocol_settings
            (id, name, configuration_schema, capabilities, enabled) VALUES
            ('mqtt', 'MQTT', $schema$
            {
                "type": "object",
                "additionalProperties": false,
                "properties": {
                    "qos": {
                        "title": "Qualité de service",
                        "type": "integer",
                        "enum": [
                            0,
                            1
                        ],
                        "default": 1
                    },
                    "keep_alive_seconds": {
                        "title": "Maintien de connexion (s)",
                        "type": "integer",
                        "minimum": 15,
                        "maximum": 120,
                        "default": 60
                    }
                }
            }
            $schema$::jsonb, '["telemetry", "commands"]'::jsonb, true),
            ('http', 'HTTP', $schema$
            {
                "type": "object",
                "additionalProperties": false,
                "properties": {
                    "poll_interval_seconds": {
                        "title": "Intervalle de lecture (s)",
                        "type": "integer",
                        "minimum": 2,
                        "maximum": 60,
                        "default": 10
                    }
                }
            }
            $schema$::jsonb, '["telemetry", "commands"]'::jsonb, true)
    """)


def downgrade() -> None:
    op.drop_table("device_credentials")
    op.drop_table("devices")
    op.drop_table("audit_logs")
    op.drop_table("protocol_settings")
    op.drop_table("outbox_events")
