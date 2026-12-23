from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Issue, Notification


def add_chat_notification(db: Session, issue: Issue, actor_id: int, message_id: int) -> set[int]:
    recipients = {issue.issue_created_by, issue.assigned_to} - {actor_id, None}
    for recipient_id in recipients:
        db.add(Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            issue_id=issue.issue_id,
            message_id=message_id,
            type="chat_message",
        ))
    return recipients


def add_assignment_notifications(db: Session, issue: Issue, actor_id: int) -> set[int]:
    if issue.assigned_to is None:
        return set()
    recipients = {issue.issue_created_by, issue.assigned_to} - {actor_id}
    for recipient_id in recipients:
        db.add(Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            issue_id=issue.issue_id,
            type="issue_assigned",
        ))
    return recipients


def list_notifications(db: Session, recipient_id: int, limit: int, before_id: int | None):
    query = select(Notification).where(Notification.recipient_id == recipient_id)
    if before_id is not None:
        query = query.where(Notification.id < before_id)
    return db.scalars(query.order_by(Notification.id.desc()).limit(limit)).all()


def count_unread(db: Session, recipient_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Notification).where(
        Notification.recipient_id == recipient_id,
        Notification.read_at.is_(None),
    ))


def mark_notification_read(db: Session, recipient_id: int, notification_id: int) -> bool:
    return _mark_read(db, recipient_id, Notification.id == notification_id)


def mark_chat_read(db: Session, recipient_id: int, issue_id: UUID, message_ids: list[int]) -> bool:
    return _mark_read(
        db,
        recipient_id,
        Notification.issue_id == issue_id,
        Notification.type == "chat_message",
        Notification.message_id.in_(message_ids),
    )


def mark_assignment_read(db: Session, recipient_id: int, issue_id: UUID) -> bool:
    return _mark_read(
        db, recipient_id, Notification.issue_id == issue_id, Notification.type == "issue_assigned"
    )


def _mark_read(db: Session, recipient_id: int, *conditions) -> bool:
    result = db.execute(update(Notification).where(
        Notification.recipient_id == recipient_id,
        Notification.read_at.is_(None),
        *conditions,
    ).values(read_at=func.now()))
    db.commit()
    return result.rowcount > 0
