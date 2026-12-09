from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_id: int
    issue_id: UUID
    message_id: int | None
    type: Literal["chat_message", "issue_assigned"]
    created_at: datetime
    read_at: datetime | None


class UnreadCount(BaseModel):
    unread_count: int


class ChatReadRequest(BaseModel):
    message_ids: Annotated[list[PositiveInt], Field(min_length=1, max_length=500)]
