
from datetime import date
from uuid import UUID
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from sqlalchemy.orm import Session

from app.api.v1.endpoints.audit_sse import router as audit_sse_router
from app.api.v1.endpoints.time_logs import router as time_logs_router
from app.core.audit_events import publish_audit_update

from app.db.session import get_db
from app.models import User, Project

from app.schemas.audit_log import AuditHistory
from app.schemas.issue import IssueListResponse, IssueUpdate, ProjectDropdownResponse
from app.schemas.my_issue import MyIssueResponse
from app.schemas.issue_message import (
    IssueMessageResponse,
    IssueMessageCreate,
)

from app.services.issue_attachment_service import (
    create_attachment_message,
    delete_attachment,
    open_attachment,
)
from app.services.attachment_validation import MAX_ATTACHMENTS, MAX_FILE_SIZE
from app.services.audit_log_service import list_issue_audit_logs
from app.services.my_issue_service import get_my_issues
from app.services.issue_service import (
    get_issue_details,
    update_issue,
    delete_issue,
)
from app.services.issue_message_service import (
    edit_issue_message,
    get_issue_messages,
    save_issue_message,
    verify_issue_chat_access,
)

from app.api.deps import get_current_user, require_roles
from app.core.dashboard_events import publish_dashboard_update
from app.core.enums import Role
from app.core.notification_events import publish_notification_updates
from app.core.chat_websocket_manager import chat_manager


router = APIRouter(
    prefix="/my-issues",
    tags=["My Issues"],
)
role_issue_router = APIRouter(tags=["Role issue lists"])
router.include_router(audit_sse_router)
router.include_router(time_logs_router)

logger = logging.getLogger(__name__)


class IssueListFilters:
    def __init__(
        self,
        search: str | None = Query(default=None),
        project_name: str | None = Query(default=None),
        issue_type: str | None = Query(default=None),
        shift: str | None = Query(default=None),
        issue_status: str | None = Query(default=None),
        date_from: date | None = Query(default=None),
        date_to: date | None = Query(default=None),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=100),
    ):
        self.search = search
        self.project_name = project_name
        self.issue_type = issue_type
        self.shift = shift
        self.issue_status = issue_status
        self.date_from = date_from
        self.date_to = date_to
        self.page = page
        self.page_size = page_size


def _issue_list_response(
    db: Session, current_user: User, filters: IssueListFilters, scope: str | None
):
    issues, total = get_my_issues(
        db=db,
        current_user=current_user,
        search=filters.search,
        project_name=filters.project_name,
        issue_type=filters.issue_type,
        shift=filters.shift,
        issue_status=filters.issue_status,
        date_from=filters.date_from,
        date_to=filters.date_to,
        scope=scope,
        page=filters.page,
        page_size=filters.page_size,
    )
    return {
        "items": issues,
        "total": total,
        "page": filters.page,
        "page_size": filters.page_size,
        "total_pages": (total + filters.page_size - 1) // filters.page_size,
    }


# --------------------------------------------------
# GET: All projects for My Issues dropdown
# --------------------------------------------------
@router.get("/projects", response_model=list[ProjectDropdownResponse])
def get_my_issue_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Project).order_by(Project.project_name.asc())
    return db.scalars(query).all()


# --------------------------------------------------
# GET: My Issues with filters and pagination
# --------------------------------------------------
@router.get("", response_model=IssueListResponse)
def read_my_issues(
    scope: Literal["created", "assigned"] | None = Query(default=None),
    filters: IssueListFilters = Depends(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _issue_list_response(db, current_user, filters, scope)


@role_issue_router.get(
    "/developer/my-issues",
    response_model=IssueListResponse,
    dependencies=[Depends(require_roles(Role.DEVELOPER))],
)
def read_developer_my_issues(
    filters: IssueListFilters = Depends(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _issue_list_response(db, current_user, filters, "created")


@role_issue_router.get(
    "/supporter/assigned-issues",
    response_model=IssueListResponse,
    dependencies=[Depends(require_roles(Role.SUPPORTER))],
)
def read_supporter_assigned_issues(
    filters: IssueListFilters = Depends(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _issue_list_response(db, current_user, filters, "assigned")


# --------------------------------------------------
# GET: Detailed issue
# --------------------------------------------------
@router.get("/{issue_id}", response_model=MyIssueResponse)
def read_my_issue_details(
    issue_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_issue_details(
        db=db,
        current_user=current_user,
        issue_id=issue_id,
    )


@router.get("/{issue_id}/audit-logs", response_model=AuditHistory)
def read_my_issue_audit_logs(
    issue_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_issue_audit_logs(db, current_user, issue_id)


# --------------------------------------------------
# GET: Previous chat messages for a particular issue
# --------------------------------------------------
@router.get(
    "/{issue_id}/messages",
    response_model=list[IssueMessageResponse],
)
def read_my_issue_messages(
    issue_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_issue_messages(
        db=db,
        current_user=current_user,
        issue_id=issue_id,
    )


# --------------------------------------------------
# POST: Send a new issue chat message
# --------------------------------------------------
@router.post(
    "/{issue_id}/messages",
    response_model=IssueMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_my_issue_message(
    issue_id: UUID,
    message_data: IssueMessageCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Save message in PostgreSQL
    saved_message, recipients = save_issue_message(
        db=db,
        current_user=current_user,
        issue_id=issue_id,
        markdown=message_data.markdown,
    )

    # Broadcast to users connected to this issue's chat
    try:
        await chat_manager.broadcast(
            issue_id,
            {
                "event": "new_message",
                "data": saved_message,
            },
        )

    except Exception:
        logger.exception(
            "Message saved, but chat broadcast failed"
        )

    await publish_notification_updates(request.app.state.dashboard_redis, recipients)
    return saved_message


async def limited_attachment_body(request: Request):
    max_request_size = MAX_ATTACHMENTS * MAX_FILE_SIZE + 256 * 1024
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_request_size:
            raise HTTPException(413, "Attachment request is too large")
        yield chunk


@router.post(
    "/{issue_id}/messages/attachments",
    response_model=IssueMessageResponse,
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["files"],
                        "properties": {
                            "files": {
                                "type": "array",
                                "items": {"type": "string", "format": "binary"},
                                "minItems": 1,
                                "maxItems": MAX_ATTACHMENTS,
                            },
                            "markdown": {"type": "string", "maxLength": 10000},
                        },
                    }
                }
            },
        }
    },
)
async def send_attachment_message(
    issue_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await run_in_threadpool(verify_issue_chat_access, db, current_user, issue_id)
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "Expected multipart/form-data")
    parser = MultiPartParser(
        request.headers,
        limited_attachment_body(request),
        max_files=MAX_ATTACHMENTS,
        max_fields=1,
        max_part_size=40_000,
    )
    try:
        form = await parser.parse()
    except MultiPartException as exc:
        raise HTTPException(422, exc.message) from exc
    try:
        files = form.getlist("files")
        markdown = form.get("markdown", "")
        if (
            form.keys() - {"files", "markdown"}
            or not all(isinstance(file, UploadFile) for file in files)
            or not isinstance(markdown, str)
        ):
            raise HTTPException(422, "Use files for uploads and markdown for optional text")
        message, recipients = await run_in_threadpool(
            create_attachment_message, db, current_user, issue_id, markdown, files
        )
    finally:
        await form.close()
    try:
        await chat_manager.broadcast(issue_id, {"event": "new_message", "data": message})
    except Exception:
        logger.exception("Attachment message saved, but chat broadcast failed")
    await publish_notification_updates(request.app.state.dashboard_redis, recipients)
    return message


@router.get("/{issue_id}/messages/attachments/{attachment_id}")
def read_attachment(
    issue_id: UUID,
    attachment_id: UUID,
    download: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    body, content_type, headers = open_attachment(db, current_user, issue_id, attachment_id, download)

    async def chunks():
        try:
            while chunk := await run_in_threadpool(body.read, 64 * 1024):
                yield chunk
        finally:
            body.close()

    return StreamingResponse(chunks(), media_type=content_type, headers=headers)


@router.delete("/{issue_id}/messages/attachments/{attachment_id}", status_code=204)
async def remove_attachment(
    issue_id: UUID,
    attachment_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event = await run_in_threadpool(delete_attachment, db, current_user, issue_id, attachment_id)
    if event is not None:
        try:
            await chat_manager.broadcast(issue_id, {"event": "attachment_deleted", "data": event})
        except Exception:
            logger.exception("Attachment deleted, but chat broadcast failed")
    return Response(status_code=204)


# --------------------------------------------------
# PATCH: Edit a chat message
# --------------------------------------------------
@router.patch("/{issue_id}/messages/{message_id}", response_model=IssueMessageResponse)
async def edit_my_issue_message(
    issue_id: UUID,
    message_id: int,
    message_data: IssueMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    message, changed = await run_in_threadpool(
        edit_issue_message, db, current_user, issue_id, message_id, message_data.markdown
    )
    if changed:
        try:
            await chat_manager.broadcast(
                issue_id, {"event": "message_edited", "data": message}
            )
        except Exception:
            logger.exception("Message edited, but chat broadcast failed")
    return message


# --------------------------------------------------
# PATCH: Update issue
# --------------------------------------------------
@router.patch("/{issue_id}", response_model=MyIssueResponse)
async def edit_my_issue(
    request: Request,
    issue_id: UUID,
    issue_data: IssueUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    update_data = issue_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update.",
        )

    # Database update and commit happen inside the service
    updated_issue, audit_changed, recipients = update_issue(
        db=db,
        current_user=current_user,
        issue_id=issue_id,
        update_data=update_data,
    )

    await publish_notification_updates(request.app.state.dashboard_redis, recipients)
    if audit_changed:
        await publish_audit_update(request.app.state.dashboard_redis, issue_id)
    await publish_dashboard_update(request.app.state.dashboard_redis)

    return updated_issue


# --------------------------------------------------
# DELETE: Delete issue
# --------------------------------------------------
@router.delete("/{issue_id}")
async def remove_my_issue(
    request: Request,
    issue_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Database deletion and commit happen inside the service
    result = delete_issue(
        db=db,
        current_user=current_user,
        issue_id=issue_id,
    )

    await publish_dashboard_update(request.app.state.dashboard_redis)

    return result
