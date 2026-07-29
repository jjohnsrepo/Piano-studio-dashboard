from datetime import date as Date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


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
    label: str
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
