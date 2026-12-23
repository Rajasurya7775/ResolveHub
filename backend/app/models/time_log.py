
from datetime import date, datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.issue import Issue
    from app.models.user import User


class TimeLog(Base):
    __tablename__ = "time_logs"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_time_logs_positive_duration"),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    issue_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("issue_management.issue_id"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user_management.user_id"),
        nullable=False,
        index=True,
    )

    logs: Mapped[datetime] = mapped_column(
        DateTime, nullable=False
    )

    work_date: Mapped[date | None]
    duration_minutes: Mapped[int | None]
    work_description: Mapped[str | None] = mapped_column(Text)
    logged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    issue: Mapped["Issue"] = relationship(
        back_populates="time_logs"
    )

    user: Mapped["User"] = relationship(
        back_populates="time_logs"
    )
