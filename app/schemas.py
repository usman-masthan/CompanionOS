from datetime import date
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Category = Literal["research", "devops", "mlops", "ibadah", "fitness", "personal"]
Priority = Literal["high", "medium", "low"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskInput(Input):
    title: Title
    category: Category = "personal"
    priority: Priority = "medium"
    due: date | None = None
    notes: Notes = ""


class TaskPatch(Input):
    title: Title | None = None
    category: Category | None = None
    priority: Priority | None = None
    due: date | None = None
    notes: Notes | None = None

    @field_validator("title", "category", "priority", "notes")
    @classmethod
    def omit_instead_of_null(cls, value):
        if value is None:
            raise ValueError("Omit this field to leave it unchanged.")
        return value


class MilestoneInput(Input):
    title: Title
    due: date
    notes: Notes = ""
    completed: bool = False


class AttemptInput(Input):
    programme: Literal["devops", "mlops"]
    challenge_number: int = Field(ge=1, le=100)
    status: Literal["completed", "attempted", "failed"] = "completed"
    duration_minutes: int = Field(default=0, ge=0, le=1440)
    notes: Notes = ""
    event_id: UUID | None = None


class ActivityInput(Input):
    title: Title
    date: date
    duration_minutes: int = Field(default=0, ge=0, le=1440)
    notes: Notes = ""


class SettingsInput(Input):
    name: str = Field(min_length=1, max_length=80)
    timezone: str = Field(min_length=1, max_length=80)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a workspace name.")
        return value.strip()

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Enter an IANA timezone, such as Asia/Colombo.") from None
        return value


class Login(Input):
    token: str = Field(min_length=1, max_length=512)
