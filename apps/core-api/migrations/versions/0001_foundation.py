"""Baseline for the initial WEConnect deployment."""

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record the foundation revision through Alembic's version table."""


def downgrade() -> None:
    """Revert the baseline revision without changing business data."""
