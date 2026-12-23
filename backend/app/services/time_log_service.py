from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TimeLog, User
from app.schemas.time_log import IssueTimeLogs, TimeLogCreate, TimeLogEntry


def create_time_log(
    db: Session, issue_id: UUID, user: User, data: TimeLogCreate
) -> TimeLogEntry:
    logged_at = datetime.now(timezone.utc)
    log = TimeLog(
        issue_id=issue_id,
        user_id=user.user_id,
        logs=logged_at.replace(tzinfo=None),
        work_date=data.work_date,
        duration_minutes=data.duration_minutes,
        work_description=data.work_description,
        logged_at=logged_at,
    )
    try:
        db.add(log)
        db.flush()
        entry = TimeLogEntry(
            id=log.id,
            employee_id=user.employee_id,
            employee_name=user.full_name,
            work_date=data.work_date,
            duration_minutes=data.duration_minutes,
            work_description=data.work_description,
            logged_at=logged_at,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return entry


def get_time_logs(db: Session, issue_id: UUID, user_id: int) -> IssueTimeLogs:
    query = (
        select(
            TimeLog.id,
            TimeLog.user_id,
            User.employee_id,
            User.full_name.label("employee_name"),
            TimeLog.work_date,
            TimeLog.duration_minutes,
            TimeLog.work_description,
            TimeLog.logged_at,
        )
        .join(User, User.user_id == TimeLog.user_id)
        .where(TimeLog.issue_id == issue_id)
        .order_by(TimeLog.logged_at.desc().nulls_last(), TimeLog.id.desc())
    )
    entries = []
    total_minutes = your_minutes = 0
    for row in db.execute(query).mappings():
        entries.append(TimeLogEntry.model_validate(row))
        duration = row["duration_minutes"] or 0
        total_minutes += duration
        if row["user_id"] == user_id:
            your_minutes += duration
    return IssueTimeLogs(
        total_minutes=total_minutes,
        total_entries=len(entries),
        your_minutes=your_minutes,
        entries=entries,
    )
