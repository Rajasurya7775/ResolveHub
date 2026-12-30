import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi.concurrency import run_in_threadpool
from redis.asyncio import Redis
from sqlalchemy import delete, inspect, select

from app.core.notification_events import publish_notification_updates
from app.db.session import SessionLocal
from app.models import Notification

logger = logging.getLogger(__name__)
BATCH_SIZE = 1000


def purge_expired_notifications(cutoff: datetime) -> set[int]:
    recipients = set()
    with SessionLocal() as db:
        # Avoid starting destructive cleanup before the retention migration is applied.
        if not inspect(db.connection()).has_index("notifications", "ix_notifications_created_at"):
            logger.warning("Notification cleanup skipped pending retention migration")
            return recipients

        expired = (
            select(Notification.id)
            .where(Notification.created_at <= cutoff)
            .order_by(Notification.created_at, Notification.id)
            .limit(BATCH_SIZE)
            .with_for_update(skip_locked=True)
        )
        statement = (
            delete(Notification)
            .where(Notification.id.in_(expired))
            .returning(Notification.recipient_id)
            .execution_options(synchronize_session=False)
        )
        while True:
            deleted = db.scalars(statement).all()
            db.commit()
            recipients.update(deleted)
            if len(deleted) < BATCH_SIZE:
                return recipients


async def run_notification_cleanup(redis: Redis, ttl: timedelta, interval: int):
    while True:
        try:
            cutoff = datetime.now(timezone.utc) - ttl
            recipients = await run_in_threadpool(purge_expired_notifications, cutoff)
            if recipients:
                await publish_notification_updates(redis, recipients)
        except Exception:
            logger.exception("Notification cleanup failed, retrying on next scheduled run")
        await asyncio.sleep(interval)
