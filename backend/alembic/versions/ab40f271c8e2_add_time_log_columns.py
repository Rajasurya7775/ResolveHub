"""Add work fields to the existing time_logs table."""

import sqlalchemy as sa
from alembic import op

revision = "ab40f271c8e2"
down_revision = "7c204587c312"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("time_logs", sa.Column("work_date", sa.Date(), nullable=True))
    op.add_column("time_logs", sa.Column("duration_minutes", sa.Integer(), nullable=True))
    op.add_column("time_logs", sa.Column("work_description", sa.Text(), nullable=True))
    op.add_column("time_logs", sa.Column("logged_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("ck_time_logs_positive_duration", "time_logs", "duration_minutes > 0")


def downgrade() -> None:
    op.drop_constraint("ck_time_logs_positive_duration", "time_logs", type_="check")
    op.drop_column("time_logs", "logged_at")
    op.drop_column("time_logs", "work_description")
    op.drop_column("time_logs", "duration_minutes")
    op.drop_column("time_logs", "work_date")
