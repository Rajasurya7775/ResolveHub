from fastapi import HTTPException, status
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.models import User

email_address = TypeAdapter(EmailStr)


def authenticate_user(db: Session, identifier: str, password: str) -> User:
    user = None
    if "\x00" not in identifier:
        try:
            email = email_address.validate_python(identifier)
        except ValidationError:
            match = User.employee_id == identifier
        else:
            match = User.email == email.lower()
        user = db.execute(select(User).where(match)).scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    return user
