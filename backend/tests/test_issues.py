from unittest.mock import AsyncMock, call

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1.router import api_router
from app.core.dashboard_events import DASHBOARD_CHANNEL, DASHBOARD_UPDATED
from app.core.notification_events import NOTIFICATIONS_UPDATED, notification_channel
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.models import Project, User

ISSUES_URL = "/api/v1/issues"


@pytest.fixture
def issue_creation():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for user_id, (name, role, status) in enumerate(
            [
                ("Surya", "SUPPORT", "ACTIVE"),
                ("Arun", "DEVELOPER", "ACTIVE"),
                ("Inactive supporter", "SUPPORTER", "INACTIVE"),
                ("Other developer", "DEVELOPER", "ACTIVE"),
                ("Admin", "ADMIN", "ACTIVE"),
                ("Asha", "SUPPORTER", "ACTIVE"),
            ],
            start=1,
        ):
            db.add(User(
                user_id=user_id, full_name=name, role=role, account_status=status,
                employee_id=f"E{user_id}", email=f"user{user_id}@example.test",
                password_hash="unused", role_type="INTERNAL",
            ))
        db.add(Project(project_id=1, project_name="Example", project_status="Active", created_by=1))
        db.commit()

    def session():
        with Session(engine) as db:
            yield db

    app = FastAPI()
    app.include_router(api_router, prefix="/api/v1")
    app.dependency_overrides[get_db] = session
    app.state.dashboard_redis = AsyncMock()
    with TestClient(app) as client:
        yield client
    engine.dispose()


def auth(user_id):
    return {"Authorization": f"Bearer {create_access_token(str(user_id))}"}


def create_issue(client, user_id, **fields):
    return client.post(
        ISSUES_URL,
        headers=auth(user_id),
        json={
            "project_id": 1,
            "issue_shift": "A",
            "issue_time": "2026-11-30T09:00:00",
            "issue_title": "Example issue",
            "issue_type": "BACKEND",
            "issue_description": "Description",
            "issue_priority": "P2",
            "issue_status": "Open",
            **fields,
        },
    )


def test_supporter_creation_preserves_assignment_and_dropdown(issue_creation):
    client = issue_creation
    developers = client.get(f"{ISSUES_URL}/developers", headers=auth(1))
    assert [user["user_id"] for user in developers.json()] == [2, 4]

    created = create_issue(client, 1, assigned_to=4)
    assert created.status_code == 201
    assert (created.json()["issue_created_by"], created.json()["assigned_to"]) == (1, 4)
    assert created.json()["assigned_at"] == created.json()["issue_created_at"]

    unassigned = create_issue(client, 1)
    assert unassigned.status_code == 201
    assert unassigned.json()["issue_created_by"] == 1
    assert unassigned.json()["assigned_to"] is None
    assert create_issue(client, 1, assigned_to=6).status_code == 400


def test_developer_creation_uses_developer_creator_and_supporter_assignee(issue_creation):
    client = issue_creation
    dropdown = client.get(f"{ISSUES_URL}/supporters", headers=auth(2))
    assert dropdown.json() == [
        {"user_id": 6, "full_name": "Asha", "employee_id": "E6"},
        {"user_id": 1, "full_name": "Surya", "employee_id": "E1"},
    ]
    assert client.get(f"{ISSUES_URL}/supporters", headers=auth(1)).status_code == 403
    assert client.get(f"{ISSUES_URL}/supporters").status_code == 401

    created = create_issue(client, 2, supporter_id=1, issue_created_by=6)
    assert created.status_code == 201
    issue = created.json()
    assert (issue["issue_created_by"], issue["assigned_to"]) == (2, 1)
    assert issue["assigned_at"] == issue["issue_created_at"]

    # Defaults preserve existing pages: Supporter My Issues uses created_by,
    # Developer Assigned Issues uses assigned_to.
    assert client.get("/api/v1/my-issues", headers=auth(1)).json()["items"] == []
    assert client.get("/api/v1/my-issues", headers=auth(2)).json()["items"] == []

    supporter_assigned = client.get(
        "/api/v1/my-issues?scope=assigned", headers=auth(1)
    )
    developer_created = client.get(
        "/api/v1/my-issues?scope=created", headers=auth(2)
    )
    assert [item["issue_id"] for item in supporter_assigned.json()["items"]] == [issue["issue_id"]]
    assert [item["issue_id"] for item in developer_created.json()["items"]] == [issue["issue_id"]]
    named_supporter_page = client.get(
        "/api/v1/supporter/assigned-issues", headers=auth(1)
    )
    named_developer_page = client.get(
        "/api/v1/developer/my-issues", headers=auth(2)
    )
    assert [item["issue_id"] for item in named_supporter_page.json()["items"]] == [issue["issue_id"]]
    developer_item = named_developer_page.json()["items"][0]
    assert developer_item["assigned_to"] == 1
    assert developer_item["assigned_to_name"] == "Surya"
    assert developer_item["assigned_at"] == issue["assigned_at"]
    assert client.get("/api/v1/supporter/assigned-issues", headers=auth(2)).status_code == 403
    assert client.get("/api/v1/developer/my-issues", headers=auth(1)).status_code == 403

    assert client.get("/api/v1/my-issues?scope=created", headers=auth(1)).json()["items"] == []
    assert client.get("/api/v1/my-issues?scope=assigned", headers=auth(2)).json()["items"] == []
    assert client.get("/api/v1/my-issues?scope=assigned", headers=auth(4)).json()["items"] == []
    assert client.app.state.dashboard_redis.publish.await_args_list == [
        call(notification_channel(1), NOTIFICATIONS_UPDATED),
        call(DASHBOARD_CHANNEL, DASHBOARD_UPDATED),
    ]


def test_reading_chat_clears_only_displayed_messages_for_the_recipient(issue_creation):
    client = issue_creation
    issue = create_issue(client, 1, assigned_to=2).json()
    issue_id = issue["issue_id"]
    messages_url = f"/api/v1/my-issues/{issue_id}/messages"
    notifications_url = "/api/v1/notifications"
    chat_read_url = f"{notifications_url}/issues/{issue_id}/chat-read"

    first = client.post(messages_url, headers=auth(1), json={"markdown": "First"})
    second = client.post(messages_url, headers=auth(1), json={"markdown": "Second"})
    assert first.status_code == second.status_code == 201

    payload = {"message_ids": [first.json()["id"]]}
    assert client.post(chat_read_url, headers=auth(1), json=payload).status_code == 204
    assert client.get(f"{notifications_url}/unread-count", headers=auth(2)).json() == {
        "unread_count": 3,
    }
    assert client.post(chat_read_url, headers=auth(2), json=payload).status_code == 204
    assert client.post(chat_read_url, headers=auth(2), json=payload).status_code == 204
    assert client.get(f"{notifications_url}/unread-count", headers=auth(2)).json() == {
        "unread_count": 2,
    }
    items = client.get(notifications_url, headers=auth(2)).json()
    assert [(item["message_id"], item["read_at"] is not None) for item in items] == [
        (second.json()["id"], False),
        (first.json()["id"], True),
        (None, False),
    ]

    assignment_read_url = f"{notifications_url}/issues/{issue_id}/assignment-read"
    assert client.post(assignment_read_url, headers=auth(1)).status_code == 204
    assert client.post(assignment_read_url, headers=auth(2)).status_code == 204
    items = client.get(notifications_url, headers=auth(2)).json()
    assert [(item["type"], item["read_at"] is not None) for item in items] == [
        ("chat_message", False),
        ("chat_message", True),
        ("issue_assigned", True),
    ]


def test_developer_creation_rejects_invalid_selection_and_reassignment(issue_creation):
    client = issue_creation
    for fields in (
        {}, {"supporter_id": 3}, {"supporter_id": 4},
        {"supporter_id": 99}, {"supporter_id": 1, "assigned_to": 4},
    ):
        assert create_issue(client, 2, **fields).status_code == 400
    assert create_issue(client, 5, assigned_to=4).status_code == 403
    assert client.get("/api/v1/my-issues", headers=auth(2)).json()["items"] == []
    client.app.state.dashboard_redis.publish.assert_not_called()
