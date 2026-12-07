"""automation rules and notifications

Revision ID: 0007_automation
Revises: 0006_dashboard_studio
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_automation"
down_revision = "0006_dashboard_studio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("mode", sa.String(length=3), nullable=False),
        sa.Column("cooldown_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_event_id", sa.Uuid(), nullable=True),
        sa.Column("last_match", sa.Boolean(), nullable=False),
        sa.Column("last_fired_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("mode IN ('AND','OR')", name=op.f("ck_rules_mode")),
        sa.CheckConstraint("cooldown_seconds BETWEEN 0 AND 86400", name=op.f("ck_rules_cooldown")),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name=op.f("fk_rules_owner_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rules")),
    )
    op.create_index("ix_rules_owner_updated", "rules", ["owner_id", "updated_at"], unique=False)
    op.create_table(
        "rule_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(length=12), nullable=False),
        sa.Column(
            "configuration",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "evaluation",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "outcome IN ('TRIGGERED','COOLDOWN')", name=op.f("ck_rule_executions_outcome")
        ),
        sa.ForeignKeyConstraint(
            ["rule_id"], ["rules.id"], name=op.f("fk_rule_executions_rule_id_rules")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rule_executions")),
        sa.UniqueConstraint("rule_id", "event_id", name=op.f("uq_rule_executions_rule_id")),
    )
    op.create_index(
        "ix_rule_executions_history", "rule_executions", ["rule_id", "executed_at"], unique=False
    )
    op.create_table(
        "rule_actions",
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("definition_id", sa.Uuid(), nullable=True),
        sa.Column(
            "config",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'COMMAND' AND device_id IS NOT NULL AND definition_id IS NOT NULL) OR "
            "(kind IN ('IN_APP','EMAIL') AND device_id IS NULL AND definition_id IS NULL)",
            name=op.f("ck_rule_actions_configuration"),
        ),
        sa.ForeignKeyConstraint(
            ["definition_id"],
            ["command_definitions.id"],
            name=op.f("fk_rule_actions_definition_id_command_definitions"),
        ),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.id"], name=op.f("fk_rule_actions_device_id_devices")
        ),
        sa.ForeignKeyConstraint(
            ["rule_id"], ["rules.id"], name=op.f("fk_rule_actions_rule_id_rules")
        ),
        sa.PrimaryKeyConstraint("rule_id", "position", name=op.f("pk_rule_actions")),
    )
    op.create_index(op.f("ix_rule_actions_device_id"), "rule_actions", ["device_id"], unique=False)
    op.create_table(
        "rule_conditions",
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("definition_id", sa.Uuid(), nullable=False),
        sa.Column("operator", sa.String(length=3), nullable=False),
        sa.Column(
            "value",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.CheckConstraint(
            "operator IN ('EQ','NE','GT','GTE','LT','LTE')",
            name=op.f("ck_rule_conditions_operator"),
        ),
        sa.ForeignKeyConstraint(
            ["definition_id"],
            ["telemetry_definitions.id"],
            name=op.f("fk_rule_conditions_definition_id_telemetry_definitions"),
        ),
        sa.ForeignKeyConstraint(
            ["rule_id"], ["rules.id"], name=op.f("fk_rule_conditions_rule_id_rules")
        ),
        sa.PrimaryKeyConstraint("rule_id", "position", name=op.f("pk_rule_conditions")),
    )
    op.create_table(
        "rule_triggers",
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("definition_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["definition_id"],
            ["telemetry_definitions.id"],
            name=op.f("fk_rule_triggers_definition_id_telemetry_definitions"),
        ),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.id"], name=op.f("fk_rule_triggers_device_id_devices")
        ),
        sa.ForeignKeyConstraint(
            ["rule_id"], ["rules.id"], name=op.f("fk_rule_triggers_rule_id_rules")
        ),
        sa.PrimaryKeyConstraint("rule_id", name=op.f("pk_rule_triggers")),
    )
    op.create_index(
        op.f("ix_rule_triggers_device_id"), "rule_triggers", ["device_id"], unique=False
    )
    op.create_table(
        "action_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("detail", sa.String(length=255), nullable=True),
        sa.Column("command_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["command_id"], ["commands.id"], name=op.f("fk_action_executions_command_id_commands")
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["rule_executions.id"],
            name=op.f("fk_action_executions_execution_id_rule_executions"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_executions")),
        sa.UniqueConstraint(
            "execution_id", "position", name=op.f("uq_action_executions_execution_id")
        ),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("rule_name", sa.String(length=100), nullable=False),
        sa.Column("device_name", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("message", sa.String(length=1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "severity IN ('INFO','WARNING','CRITICAL')", name=op.f("ck_notifications_severity")
        ),
        sa.ForeignKeyConstraint(
            ["id"], ["action_executions.id"], name=op.f("fk_notifications_id_action_executions")
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["users.id"], name=op.f("fk_notifications_recipient_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_recipient_read",
        "notifications",
        ["recipient_id", "read_at"],
        unique=False,
    )
    op.create_table(
        "notification_deliveries",
        sa.Column("notification_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=15), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("requested_email", sa.String(length=254), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.String(length=80), nullable=True),
        sa.CheckConstraint(
            "channel IN ('IN_APP','EMAIL')", name=op.f("ck_notification_deliveries_channel")
        ),
        sa.CheckConstraint(
            "status IN ('PENDING','ACCEPTED','RETRY_PENDING','FAILED')",
            name=op.f("ck_notification_deliveries_status"),
        ),
        sa.CheckConstraint(
            "attempts BETWEEN 0 AND 3", name=op.f("ck_notification_deliveries_attempts")
        ),
        sa.ForeignKeyConstraint(
            ["notification_id"],
            ["notifications.id"],
            name=op.f("fk_notification_deliveries_notification_id_notifications"),
        ),
        sa.PrimaryKeyConstraint(
            "notification_id", "channel", name=op.f("pk_notification_deliveries")
        ),
    )
    op.create_index(
        "ix_notification_deliveries_due",
        "notification_deliveries",
        ["channel", "status", "next_attempt_at"],
        unique=False,
    )
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "email_verified")
    op.drop_index("ix_notification_deliveries_due", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
    op.drop_index("ix_notifications_recipient_read", table_name="notifications")
    op.drop_table("notifications")
    op.drop_table("action_executions")
    op.drop_index(op.f("ix_rule_triggers_device_id"), table_name="rule_triggers")
    op.drop_table("rule_triggers")
    op.drop_table("rule_conditions")
    op.drop_index(op.f("ix_rule_actions_device_id"), table_name="rule_actions")
    op.drop_table("rule_actions")
    op.drop_index("ix_rule_executions_history", table_name="rule_executions")
    op.drop_table("rule_executions")
    op.drop_index("ix_rules_owner_updated", table_name="rules")
    op.drop_table("rules")
