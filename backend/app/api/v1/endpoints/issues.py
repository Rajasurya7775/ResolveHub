
from uuid import uuid4
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.enums import Role, AccountStatus
from app.core.dashboard_events import publish_dashboard_update
from app.core.notification_events import publish_notification_updates
from app.services.notification_service import add_assignment_notifications
from app.db.session import get_db
from app.models import Issue, Project, User
from app.schemas.issue import (
    IssueCreate,
    IssueResponse,
    ProjectDropdownResponse,
    DeveloperDropdownResponse,
    SupporterDropdownResponse,
)

router = APIRouter(
    prefix="/issues",
    tags=["Issue Management"],
)

logger = logging.getLogger(__name__)
require_issue_creator = require_roles(Role.SUPPORTER, Role.DEVELOPER)
require_developer = require_roles(Role.DEVELOPER)
SUPPORTER_ROLES = (Role.SUPPORTER, "SUPPORT")


def _role_value(user: User) -> str:
    role = getattr(user.role, "value", user.role)
    return str(role).strip().upper()


# --------------------------------------------------
# GET: Load active projects
# --------------------------------------------------
@router.get(
    "/projects",
    response_model=list[ProjectDropdownResponse],
)
def get_issue_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Project).order_by(Project.project_name.asc())
    return db.scalars(query).all()


# --------------------------------------------------
# GET: Load active developers
# --------------------------------------------------
@router.get(
    "/developers",
    response_model=list[DeveloperDropdownResponse],
)
def get_issue_developers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = (
        select(User)
        .where(
            User.role == Role.DEVELOPER,
            User.account_status == AccountStatus.ACTIVE,
        )
        .order_by(User.full_name.asc())
    )

    return db.scalars(query).all()


@router.get(
    "/supporters",
    response_model=list[SupporterDropdownResponse],
    dependencies=[Depends(require_developer)],
)
def get_issue_supporters(
    db: Session = Depends(get_db),
):
    query = (
        select(User)
        .where(
            func.upper(func.trim(User.role)).in_(SUPPORTER_ROLES),
            User.account_status == AccountStatus.ACTIVE,
        )
        .order_by(User.full_name.asc())
    )
    return db.scalars(query).all()


# --------------------------------------------------
# POST: Create a new issue
# --------------------------------------------------
@router.post(
    "",
    response_model=IssueResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_issue(
    request: Request,
    issue_data: IssueCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_issue_creator),
):
    project = db.get(Project, issue_data.project_id)

    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected project does not exist.",
        )

    created_by = current_user.user_id
    assigned_to = issue_data.assigned_to
    if _role_value(current_user) == Role.DEVELOPER:
        if assigned_to is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Select a supporter using supporter_id; assignees cannot be overridden.",
            )
        if issue_data.supporter_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Select a supporter.",
            )
        supporter = db.get(User, issue_data.supporter_id)
        if (
            supporter is None
            or _role_value(supporter) not in SUPPORTER_ROLES
            or str(getattr(supporter.account_status, "value", supporter.account_status)).strip().upper()
            != AccountStatus.ACTIVE
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected supporter is not active or valid.",
            )
        assigned_to = supporter.user_id
    elif assigned_to is not None:
        try:
            assigned_to = int(assigned_to)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected developer is not active or valid.",
            )

        developer = db.get(User, assigned_to)

        if (
            developer is None
            or _role_value(developer) != Role.DEVELOPER
            or str(getattr(developer.account_status, "value", developer.account_status)).strip().upper()
            != AccountStatus.ACTIVE
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected developer is not active or valid.",
            )

    issue_number = f"ISS-{uuid4().hex[:10].upper()}"

    new_issue = Issue(
        issue_number=issue_number,
        project_id=issue_data.project_id,
        issue_shift=issue_data.issue_shift,
        issue_time=issue_data.issue_time,
        shift_date=issue_data.issue_time.date(),
        issue_title=issue_data.issue_title,
        issue_type=issue_data.issue_type,
        issue_description=issue_data.issue_description,
        rca=issue_data.rca,
        issue_status=issue_data.issue_status,
        issue_priority=str(getattr(issue_data.issue_priority, "value", issue_data.issue_priority)),
        issue_created_by=created_by,
        assigned_to=assigned_to,
    )

    try:
        db.add(new_issue)
        db.flush()

        db.refresh(
            new_issue,
            attribute_names=["issue_created_at"],
        )

        if new_issue.assigned_to is not None:
            new_issue.assigned_at = new_issue.issue_created_at

        recipients = add_assignment_notifications(db, new_issue, current_user.user_id)
        db.commit()
        db.refresh(new_issue)

    except Exception:
        db.rollback()
        logger.exception("Issue creation failed")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create issue. Please try again.",
        )

    await publish_notification_updates(request.app.state.dashboard_redis, recipients)
    await publish_dashboard_update(request.app.state.dashboard_redis)

    return new_issue
