"""Persist device commands and execution states."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_commands"
down_revision = "0004_telemetry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commands",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("device_profiles.id"), nullable=False),
        sa.Column(
            "protocol_id", sa.String(64), sa.ForeignKey("protocol_settings.id"), nullable=False
        ),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("command_key", sa.String(64), nullable=False),
        sa.Column("command_label", sa.String(120), nullable=False),
        sa.Column("parameters", JSONB(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("device_id", "request_id"),
        sa.CheckConstraint(
            "status IN ('PENDING','DISPATCHED','SUCCEEDED','FAILED','EXPIRED')",
            name=op.f("ck_commands_status"),
        ),
        sa.CheckConstraint("source IN ('MANUAL','AUTOMATION')", name=op.f("ck_commands_source")),
    )
    op.create_index("ix_commands_device_created", "commands", ["device_id", "created_at", "id"])
    op.create_index("ix_commands_status_expiry", "commands", ["status", "expires_at"])


def downgrade() -> None:
    op.drop_table("commands")
