import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1.endpoints.auth import router
from app.core.security import decode_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.models import User

PASSWORD = "correct-password"
LOGIN_URL = "/api/v1/auth/login"


@pytest.fixture(scope="module")
def auth_client():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    password_hash = hash_password(PASSWORD)
    with Session(engine) as db:
        for user_id, role, status in (
            (1, "SUPPORT", "ACTIVE"),
            (2, "DEVELOPER", "ACTIVE"),
            (3, "DEVELOPER", "INACTIVE"),
        ):
            db.add(User(
                user_id=user_id,
                employee_id=f"EMP-{user_id}",
                full_name=f"User {user_id}",
                email=f"user{user_id}@example.com",
                password_hash=password_hash,
                role=role,
                role_type="INTERNAL",
                account_status=status,
            ))
        db.commit()

    def session():
        with Session(engine) as db:
            yield db

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = session
    with TestClient(app) as client:
        yield client
    engine.dispose()


@pytest.mark.parametrize(
    "field, identifier, role, user_id",
    [
        ("email", "USER1@Example.com", "Support", 1),
        ("identifier", "user2@example.com", "developer", 2),
        ("identifier", "EMP-1", "Support", 1),
        ("identifier", "EMP-2", "developer", 2),
    ],
)
def test_login_issues_token_for_protected_route(auth_client, field, identifier, role, user_id):
    response = auth_client.post(
        LOGIN_URL, json={field: identifier, "password": PASSWORD, "role": role}
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert response.json() == {"access_token": token, "token_type": "bearer"}
    assert decode_access_token(token)["sub"] == str(user_id)
    profile = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["employee_id"] == f"EMP-{user_id}"


@pytest.mark.parametrize(
    "identifier, password",
    [
        ("user2@example.com", "wrong-password"),
        ("EMP-2", "wrong-password"),
        ("unknown@example.com", PASSWORD),
        ("unknown@example", PASSWORD),
        ("EMP-99", PASSWORD),
    ],
)
def test_invalid_credentials_use_same_error(auth_client, identifier, password):
    response = auth_client.post(
        LOGIN_URL, json={"identifier": identifier, "password": password, "role": "developer"}
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}


@pytest.mark.parametrize(
    "identifier, role, detail",
    [
        ("EMP-3", "developer", "Account is not active"),
        ("EMP-1", "developer", "You are not authorized to access the developer role"),
        ("user2@example.com", "Support", "You are not authorized to access the Support role"),
    ],
)
def test_login_preserves_account_and_role_checks(auth_client, identifier, role, detail):
    response = auth_client.post(
        LOGIN_URL, json={"identifier": identifier, "password": PASSWORD, "role": role}
    )
    assert response.status_code == 403
    assert response.json() == {"detail": detail}
