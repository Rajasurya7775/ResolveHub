import json
import logging
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

TIME_LOG_CREATED = "time_log_created"
logger = logging.getLogger(__name__)


def time_log_channel(issue_id: UUID) -> str:
    return f"issue:{issue_id}:time_logs"


async def publish_time_log_created(redis: Redis, issue_id: UUID, log_id: int) -> None:
    payload = {"event": TIME_LOG_CREATED, "issue_id": str(issue_id), "log_id": log_id}
    try:
        await redis.publish(time_log_channel(issue_id), json.dumps(payload))
    except RedisError:
        logger.exception("Time log %s was saved but its notification could not be published", log_id)
