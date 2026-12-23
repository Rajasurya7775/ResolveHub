import logging
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.sse import EventSourceResponse, ServerSentEvent
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.api.deps import bearer_scheme, get_current_user
from app.core.notification_events import (
    NOTIFICATIONS_UPDATED,
    notification_channel,
    publish_notification_updates,
)
from app.db.session import get_db
from app.models import User
from app.schemas.notification import ChatReadRequest, NotificationResponse, UnreadCount
from app.services.notification_service import (
    count_unread,
    list_notifications,
    mark_assignment_read,
    mark_chat_read,
    mark_notification_read,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])
logger = logging.getLogger(__name__)


@router.get("", response_model=list[NotificationResponse])
def get_notifications(
    limit: int = Query(50, ge=1, le=100),
    before_id: int | None = Query(None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_notifications(db, current_user.user_id, limit, before_id)


@router.get("/unread-count", response_model=UnreadCount)
def get_unread_count(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return UnreadCount(unread_count=count_unread(db, current_user.user_id))


@router.patch("/{notification_id}/read", status_code=204)
async def read_notification(
    notification_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipient_id = current_user.user_id
    if await run_in_threadpool(mark_notification_read, db, recipient_id, notification_id):
        await publish_notification_updates(request.app.state.dashboard_redis, {recipient_id})
    return Response(status_code=204)


@router.post("/issues/{issue_id}/chat-read", status_code=204)
async def read_chat_notifications(
    issue_id: UUID,
    payload: ChatReadRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipient_id = current_user.user_id
    if await run_in_threadpool(mark_chat_read, db, recipient_id, issue_id, payload.message_ids):
        await publish_notification_updates(request.app.state.dashboard_redis, {recipient_id})
    return Response(status_code=204)


@router.post("/issues/{issue_id}/assignment-read", status_code=204)
async def read_issue_assignment_notifications(
    issue_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipient_id = current_user.user_id
    if await run_in_threadpool(mark_assignment_read, db, recipient_id, issue_id):
        await publish_notification_updates(request.app.state.dashboard_redis, {recipient_id})
    return Response(status_code=204)


def authorize_notification_stream(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db, scope="function"),
) -> int:
    return get_current_user(credentials, db).user_id


@router.get("/events", response_class=EventSourceResponse)
async def notification_events(
    request: Request,
    recipient_id: int = Depends(authorize_notification_stream, scope="function"),
) -> AsyncIterator[ServerSentEvent]:
    redis = request.app.state.dashboard_redis
    try:
        async with redis.pubsub() as subscription:
            await subscription.subscribe(notification_channel(recipient_id))
            while True:
                message = await subscription.get_message(timeout=1)
                if message and message["type"] in {"subscribe", "message"}:
                    yield ServerSentEvent(
                        event=NOTIFICATIONS_UPDATED,
                        data={"event": NOTIFICATIONS_UPDATED},
                        retry=3000,
                    )
    except RedisError:
        logger.exception("Notification Redis subscription ended")
        yield ServerSentEvent(comment="Notification subscription unavailable", retry=3000)
