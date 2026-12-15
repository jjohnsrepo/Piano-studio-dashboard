from datetime import date as Date, datetime as DateTime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class StudentCreate(BaseModel):
    name: str
    age: Optional[int] = Field(default=None, ge=1, le=120)
    parent_name: Optional[str] = None
    first_lesson_date: Optional[Date] = None
    additional_notes: Optional[str] = None
    rate: Optional[float] = Field(default=None, ge=0)
    lesson_length: Optional[int] = Field(default=None, ge=1)
    out_of_teaching_range: bool = False
    travel_fee_amount: Optional[float] = Field(default=None, ge=0)
    lesson_interval: Literal["weekly", "biweekly"] = "weekly"


class StudentUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=1, le=120)
    parent_name: Optional[str] = None
    first_lesson_date: Optional[Date] = None
    rate: Optional[float] = Field(default=None, ge=0)
    lesson_length: Optional[int] = Field(default=None, ge=1)
    out_of_teaching_range: Optional[bool] = None
    travel_fee_amount: Optional[float] = Field(default=None, ge=0)
    lesson_interval: Optional[Literal["weekly", "biweekly"]] = None


class StudentResponse(BaseModel):
    id: str
    name: str
    age: Optional[int] = None
    parent_name: Optional[str] = None
    first_lesson_date: Optional[Date] = None
    next_lesson_date: Optional[Date] = None
    next_lesson_overdue: bool = False
    rate: Optional[float] = None
    lesson_length: Optional[int] = None
    out_of_teaching_range: bool = False
    has_overdue_payments: bool = False
    travel_fee_amount: Optional[float] = None
    lesson_interval: Literal["weekly", "biweekly"] = "weekly"
    is_archived: bool = False
    archived_at: Optional[DateTime] = None


class StudentLifecycleRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or None


class StudentPermanentDeleteRequest(BaseModel):
    confirmation_name: str


class StudentStatusEventResponse(BaseModel):
    id: str
    student_id: str
    event_type: Literal["archived", "restored"]
    occurred_at: DateTime
    source: Literal["web", "mcp"]
    reason: Optional[str] = None


class LessonCreate(BaseModel):
    date: Date
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None
    clear_plan: bool = False


class LessonUpdate(BaseModel):
    date: Optional[Date] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("date", mode="before")
    @classmethod
    def reject_null_date(cls, value):
        if value is None:
            raise ValueError("date cannot be null; omit the field to keep the existing date")
        return value


class LessonResponse(BaseModel):
    id: str
    student_id: str
    date: Date
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class PaymentUpdate(BaseModel):
    paid: bool
    paid_date: Optional[Date] = None
    amount: Optional[float] = Field(default=None, ge=0)
    notes: Optional[str] = None


class PaymentWeekResponse(BaseModel):
    id: Optional[str] = None
    week: int
    week_start: Date
    billing_year: int
    billing_month: str
    label: str
    lesson_dates: list[Date] = Field(default_factory=list)
    paid: bool
    paid_date: Optional[Date] = None
    amount: Optional[float] = None
    notes: Optional[str] = None
    lesson_week: bool = True
    due: bool = False
    upcoming: bool = False


class TravelFeeResponse(BaseModel):
    id: Optional[str] = None
    paid: bool
    paid_date: Optional[Date] = None
    amount: Optional[float] = None
    notes: Optional[str] = None
    due: bool = False


class MonthPaymentsResponse(BaseModel):
    month: str
    weeks: list[PaymentWeekResponse]
    paid_due_count: int
    due_count: int
    upcoming_count: int
    travel_fee: Optional[TravelFeeResponse] = None


class PaymentDashboardResponse(BaseModel):
    as_of_date: Date
    months: list[MonthPaymentsResponse]


class NoteCreate(BaseModel):
    date: Date
    note: str


class NoteUpdate(BaseModel):
    date: Optional[Date] = None
    note: Optional[str] = None


class NoteResponse(BaseModel):
    id: str
    student_id: str
    date: Date
    note: str


class StudentMaterialCreate(BaseModel):
    title: str
    item_type: Literal["piece", "method_book"]
    composer_author: Optional[str] = None
    started_date: Optional[Date] = None
    status: Literal["in_progress", "completed", "dropped"] = "in_progress"
    ended_date: Optional[Date] = None
    notes: Optional[str] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title cannot be blank")
        return value

    @field_validator("composer_author", "notes")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.status == "in_progress" and self.ended_date is not None:
            raise ValueError("in-progress material cannot have an ended date")
        if (
            self.started_date is not None
            and self.ended_date is not None
            and self.ended_date < self.started_date
        ):
            raise ValueError("ended date cannot be earlier than started date")
        return self


class StudentMaterialUpdate(BaseModel):
    title: Optional[str] = None
    item_type: Optional[Literal["piece", "method_book"]] = None
    composer_author: Optional[str] = None
    started_date: Optional[Date] = None
    status: Optional[Literal["in_progress", "completed", "dropped"]] = None
    ended_date: Optional[Date] = None
    notes: Optional[str] = None

    @field_validator("title", mode="before")
    @classmethod
    def validate_title(cls, value):
        if value is None:
            raise ValueError("title cannot be null")
        value = value.strip()
        if not value:
            raise ValueError("title cannot be blank")
        return value

    @field_validator("item_type", "status", mode="before")
    @classmethod
    def reject_null_required_fields(cls, value, info):
        if value is None:
            raise ValueError(f"{info.field_name} cannot be null")
        return value

    @field_validator("composer_author", "notes")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or None


class StudentMaterialResponse(BaseModel):
    id: str
    student_id: str
    title: str
    item_type: Literal["piece", "method_book"]
    composer_author: Optional[str] = None
    started_date: Optional[Date] = None
    status: Literal["in_progress", "completed", "dropped"]
    ended_date: Optional[Date] = None
    notes: Optional[str] = None


class LessonPlanUpdate(BaseModel):
    scheduled_date: Optional[Date] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class LessonPlanResponse(BaseModel):
    id: str
    student_id: str
    scheduled_date: Optional[Date] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None
    updated_at: str
