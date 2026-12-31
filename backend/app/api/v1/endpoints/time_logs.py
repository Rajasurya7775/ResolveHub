import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.sse import EventSourceResponse, ServerSentEvent
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.api.deps import bearer_scheme, get_current_user, require_roles
from app.core.enums import Role
from app.core.time_log_events import TIME_LOG_CREATED, publish_time_log_created, time_log_channel
from app.db.session import get_db
from app.models import User
from app.schemas.time_log import IssueTimeLogs, TimeLogCreate, TimeLogEntry
from app.services.issue_service import get_issue_details
from app.services.time_log_service import create_time_log, get_time_logs

router = APIRouter(prefix="/{issue_id}/time-logs")
logger = logging.getLogger(__name__)
require_assigned_user = require_roles(Role.DEVELOPER, Role.SUPPORTER)


def save_time_log(
    issue_id: UUID,
    data: TimeLogCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_assigned_user)],
) -> TimeLogEntry:
    issue = get_issue_details(db, user, issue_id)
    if issue.assigned_to != user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Time logs can only be added to issues assigned to you.",
        )
    return create_time_log(db, issue_id, user, data)


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_time_log(
    request: Request,
    issue_id: UUID,
    entry: Annotated[TimeLogEntry, Depends(save_time_log)],
) -> TimeLogEntry:
    await publish_time_log_created(request.app.state.dashboard_redis, issue_id, entry.id)
    return entry


@router.get("")
def list_time_logs(
    issue_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> IssueTimeLogs:
    get_issue_details(db, user, issue_id)
    return get_time_logs(db, issue_id, user.user_id)


def authorize_time_log_stream(
    issue_id: UUID,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db, scope="function")],
) -> None:
    get_issue_details(db, get_current_user(credentials, db), issue_id)


@router.get(
    "/stream",
    response_class=EventSourceResponse,
    dependencies=[Depends(authorize_time_log_stream, scope="function")],
)
async def stream_time_logs(request: Request, issue_id: UUID) -> AsyncIterator[ServerSentEvent]:
    redis = request.app.state.dashboard_redis
    channel = time_log_channel(issue_id)
    issue_key = str(issue_id)
    try:
        async with redis.pubsub() as subscription:
            await subscription.subscribe(channel)
            while True:
                message = await subscription.get_message(timeout=1)
                if not message or message["channel"] not in (channel, channel.encode()):
                    continue
                if message["type"] == "subscribe":
                    yield ServerSentEvent(event="ready", data={"issue_id": issue_key}, retry=3000)
                elif message["type"] == "message":
                    try:
                        payload = json.loads(message["data"])
                    except (ValueError, TypeError):
                        continue
                    if (
                        isinstance(payload, dict)
                        and payload.get("event") == TIME_LOG_CREATED
                        and payload.get("issue_id") == issue_key
                        and type(payload.get("log_id")) is int
                    ):
                        yield ServerSentEvent(
                            event=TIME_LOG_CREATED,
                            data={
                                "event": TIME_LOG_CREATED,
                                "issue_id": issue_key,
                                "log_id": payload["log_id"],
                            },
                        )
    except RedisError:
        logger.exception("Time log subscription ended for issue %s", issue_id)
        yield ServerSentEvent(comment="Time log subscription unavailable", retry=3000)
