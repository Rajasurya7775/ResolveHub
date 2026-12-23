"""Add issue notifications."""

import sqlalchemy as sa
from alembic import op

revision = "93e7b1c5a420"
down_revision = "ab40f271c8e2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("user_management.user_id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("user_management.user_id"), nullable=False),
        sa.Column("issue_id", sa.Uuid(), sa.ForeignKey("issue_management.issue_id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("issue_messages_management.id", ondelete="CASCADE")),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("message_id", "recipient_id", name="uq_notification_message_recipient"),
    )
    op.create_index("ix_notifications_recipient_id_id", "notifications", ["recipient_id", "id"])
    op.create_index("ix_notifications_recipient_read", "notifications", ["recipient_id", "read_at"])


def downgrade():
    op.drop_table("notifications")
