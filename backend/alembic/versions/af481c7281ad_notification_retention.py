"""Index notification creation time for retention cleanup."""

from alembic import op

revision = "af481c7281ad"
down_revision = "93e7b1c5a420"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])


def downgrade():
    op.drop_index("ix_notifications_created_at", table_name="notifications")
