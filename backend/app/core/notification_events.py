import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

NOTIFICATIONS_UPDATED = "notifications_updated"
logger = logging.getLogger(__name__)


def notification_channel(recipient_id: int) -> str:
    return f"resolvehub:notifications:{recipient_id}"


async def publish_notification_updates(redis: Redis, recipients: set[int]) -> None:
    for recipient_id in recipients:
        try:
            await redis.publish(notification_channel(recipient_id), NOTIFICATIONS_UPDATED)
        except RedisError:
            logger.exception("Could not publish notification update for user %s", recipient_id)
