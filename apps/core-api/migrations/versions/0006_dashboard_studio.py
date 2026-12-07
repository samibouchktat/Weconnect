"""Add saved dashboards, grid widgets and authorized bindings."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006_dashboard_studio"
down_revision = "0005_commands"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dashboards",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(op.f("ix_dashboards_owner_id"), "dashboards", ["owner_id"])
    op.create_table(
        "widgets",
        sa.Column(
            "dashboard_id",
            sa.Uuid(),
            sa.ForeignKey("dashboards.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("x", sa.Integer(), nullable=False),
        sa.Column("y", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("options", JSONB(), nullable=False),
        sa.CheckConstraint(
            "x >= 0 AND y >= 0 AND width >= 2 AND height >= 2"
            " AND x + width <= 12 AND y + height <= 72",
            name=op.f("ck_widgets_grid_bounds"),
        ),
    )
    op.create_table(
        "widget_bindings",
        sa.Column("dashboard_id", sa.Uuid(), primary_key=True),
        sa.Column("widget_id", sa.Uuid(), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column(
            "telemetry_id", sa.Uuid(), sa.ForeignKey("telemetry_definitions.id"), nullable=True
        ),
        sa.Column("command_id", sa.Uuid(), sa.ForeignKey("command_definitions.id"), nullable=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("parameter_key", sa.String(64), nullable=True),
        sa.Column("parameters", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["dashboard_id", "widget_id"],
            ["widgets.dashboard_id", "widgets.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "(kind = 'TELEMETRY' AND telemetry_id IS NOT NULL AND command_id IS NULL)"
            " OR (kind = 'COMMAND' AND command_id IS NOT NULL AND telemetry_id IS NULL)"
            " OR (kind = 'DEVICE_STATUS' AND telemetry_id IS NULL AND command_id IS NULL)",
            name=op.f("ck_widget_bindings_source_kind"),
        ),
    )


def downgrade() -> None:
    op.drop_table("widget_bindings")
    op.drop_table("widgets")
    op.drop_table("dashboards")
