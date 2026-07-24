from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


class StudentCreate(BaseModel):
    name: str
    age: Optional[int] = Field(default=None, ge=1, le=120)
    parent_name: Optional[str] = None
    first_lesson_date: Optional[date] = None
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
    first_lesson_date: Optional[date] = None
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
    first_lesson_date: Optional[date] = None
    next_lesson_date: Optional[date] = None
    rate: Optional[float] = None
    lesson_length: Optional[int] = None
    out_of_teaching_range: bool = False
    has_overdue_payments: bool = False
    travel_fee_amount: Optional[float] = None
    lesson_interval: Literal["weekly", "biweekly"] = "weekly"


class LessonCreate(BaseModel):
    date: date
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None
    clear_plan: bool = False


class LessonUpdate(BaseModel):
    date: Optional[date] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class LessonResponse(BaseModel):
    id: str
    student_id: str
    date: date
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class PaymentUpdate(BaseModel):
    paid: bool
    paid_date: Optional[date] = None
    amount: Optional[float] = Field(default=None, ge=0)
    notes: Optional[str] = None


class PaymentWeekResponse(BaseModel):
    id: Optional[str] = None
    week: int
    week_start: date
    label: str
    paid: bool
    paid_date: Optional[date] = None
    amount: Optional[float] = None
    notes: Optional[str] = None
    lesson_week: bool = True
    due: bool = False
    upcoming: bool = False


class TravelFeeResponse(BaseModel):
    id: Optional[str] = None
    paid: bool
    paid_date: Optional[date] = None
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
    as_of_date: date
    months: list[MonthPaymentsResponse]


class NoteCreate(BaseModel):
    date: date
    note: str


class NoteUpdate(BaseModel):
    date: Optional[date] = None
    note: Optional[str] = None


class NoteResponse(BaseModel):
    id: str
    student_id: str
    date: date
    note: str


class LessonPlanUpdate(BaseModel):
    scheduled_date: Optional[date] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class LessonPlanResponse(BaseModel):
    id: str
    student_id: str
    scheduled_date: Optional[date] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None
    updated_at: str
