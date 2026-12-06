"""Persist validated telemetry and processing decisions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_telemetry"
down_revision = "0003_device_management"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "processed_events",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("result", sa.String(16), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "telemetry_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column(
            "telemetry_definition_id",
            sa.Uuid(),
            sa.ForeignKey("telemetry_definitions.id"),
            nullable=False,
        ),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("value", JSONB(), nullable=False),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("event_id", "telemetry_definition_id"),
    )
    op.create_index(
        "ix_telemetry_records_device_measured",
        "telemetry_records",
        ["device_id", "measured_at", "id"],
    )
    op.create_index(
        "ix_telemetry_records_device_key_measured",
        "telemetry_records",
        ["device_id", "key", "measured_at", "id"],
    )


def downgrade() -> None:
    op.drop_table("telemetry_records")
    op.drop_table("processed_events")
