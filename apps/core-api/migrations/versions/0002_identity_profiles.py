"""Persist accounts, rotating sessions and versioned device profiles."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_identity_profiles"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('ADMIN', 'CLIENT')", name=op.f("ck_users_role")),
        sa.CheckConstraint("status IN ('ACTIVE', 'SUSPENDED')", name=op.f("ck_users_status")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "device_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("visibility", sa.String(length=7), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(visibility = 'PUBLIC' AND owner_id IS NULL)"
            " OR (visibility = 'PRIVATE' AND owner_id IS NOT NULL AND owner_id = created_by)",
            name=op.f("ck_device_profiles_visibility_owner"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_device_profiles_positive_version")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_device_profiles_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["family_id"],
            ["device_profiles.id"],
            name=op.f("fk_device_profiles_family_id_device_profiles"),
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_device_profiles_owner_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_profiles")),
        sa.UniqueConstraint("family_id", "version", name=op.f("uq_device_profiles_family_id")),
    )
    op.create_index(
        op.f("ix_device_profiles_owner_id"), "device_profiles", ["owner_id"], unique=False
    )
    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_sessions_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_sessions_expires_at"), "refresh_sessions", ["expires_at"], unique=False
    )
    op.create_index(
        "ix_refresh_sessions_user_family",
        "refresh_sessions",
        ["user_id", "family_id"],
        unique=False,
    )
    op.create_index(
        "uq_refresh_sessions_active_family",
        "refresh_sessions",
        ["family_id"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL AND revoked_at IS NULL"),
        sqlite_where=sa.text("used_at IS NULL AND revoked_at IS NULL"),
    )
    op.create_table(
        "command_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("parameters", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["device_profiles.id"],
            name=op.f("fk_command_definitions_profile_id_device_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_command_definitions")),
        sa.UniqueConstraint("profile_id", "key", name=op.f("uq_command_definitions_profile_id")),
    )
    op.create_table(
        "telemetry_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("data_type", sa.String(length=10), nullable=False),
        sa.Column("unit", sa.String(length=30), nullable=True),
        sa.Column("constraints", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint(
            "data_type IN ('NUMBER', 'INTEGER', 'BOOLEAN', 'STRING', 'LOCATION')",
            name=op.f("ck_telemetry_definitions_data_type"),
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["device_profiles.id"],
            name=op.f("fk_telemetry_definitions_profile_id_device_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_telemetry_definitions")),
        sa.UniqueConstraint("profile_id", "key", name=op.f("uq_telemetry_definitions_profile_id")),
    )


def downgrade() -> None:
    op.drop_table("telemetry_definitions")
    op.drop_table("command_definitions")
    op.drop_index(op.f("ix_refresh_sessions_expires_at"), table_name="refresh_sessions")
    op.drop_index("ix_refresh_sessions_user_family", table_name="refresh_sessions")
    op.drop_index(
        "uq_refresh_sessions_active_family",
        table_name="refresh_sessions",
        postgresql_where=sa.text("used_at IS NULL AND revoked_at IS NULL"),
        sqlite_where=sa.text("used_at IS NULL AND revoked_at IS NULL"),
    )
    op.drop_table("refresh_sessions")
    op.drop_index(op.f("ix_device_profiles_owner_id"), table_name="device_profiles")
    op.drop_table("device_profiles")
    op.drop_table("users")
