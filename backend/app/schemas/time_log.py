from datetime import date, datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

MAX_DURATION_MINUTES = 2_147_483_647


class TimeLogCreate(BaseModel):
    work_date: date
    hours: int = Field(strict=True, ge=0, le=MAX_DURATION_MINUTES // 60)
    minutes: int = Field(strict=True, ge=0, le=59)
    work_description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1)
    ]

    @field_validator("work_date", mode="before")
    @classmethod
    def validate_work_date(cls, value: object) -> date:
        if type(value) is date:
            return value
        if isinstance(value, str):
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                pass
            else:
                if parsed.isoformat() == value:
                    return parsed
        raise ValueError("Work date must use YYYY-MM-DD")

    @field_validator("work_description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Work description cannot contain a null character")
        return value

    @property
    def duration_minutes(self) -> int:
        return self.hours * 60 + self.minutes

    @model_validator(mode="after")
    def validate_duration(self) -> Self:
        if not 0 < self.duration_minutes <= MAX_DURATION_MINUTES:
            raise ValueError("Duration must be positive and fit in a PostgreSQL integer")
        return self


class TimeLogEntry(BaseModel):
    id: int
    employee_id: str
    employee_name: str
    work_date: date | None
    duration_minutes: int | None
    work_description: str | None
    logged_at: datetime | None


class IssueTimeLogs(BaseModel):
    total_minutes: int
    total_entries: int
    your_minutes: int
    entries: list[TimeLogEntry]
