from typing import Optional

from pydantic import BaseModel


class StudentCreate(BaseModel):
    name: str
    age: Optional[int] = None
    parent_name: Optional[str] = None
    first_lesson_date: Optional[str] = None
    additional_notes: Optional[str] = None
    rate: Optional[float] = None
    lesson_length: Optional[int] = None
    out_of_teaching_range: bool = False
    travel_fee_amount: Optional[float] = None
    lesson_interval: str = "weekly"


class StudentUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    parent_name: Optional[str] = None
    first_lesson_date: Optional[str] = None
    rate: Optional[float] = None
    lesson_length: Optional[int] = None
    out_of_teaching_range: Optional[bool] = None
    travel_fee_amount: Optional[float] = None
    lesson_interval: Optional[str] = None


class StudentResponse(BaseModel):
    id: str
    name: str
    age: Optional[int] = None
    parent_name: Optional[str] = None
    first_lesson_date: Optional[str] = None
    next_lesson_date: Optional[str] = None
    rate: Optional[float] = None
    lesson_length: Optional[int] = None
    out_of_teaching_range: bool = False
    has_overdue_payments: bool = False
    travel_fee_amount: Optional[float] = None
    lesson_interval: str = "weekly"


class LessonCreate(BaseModel):
    date: str
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class LessonUpdate(BaseModel):
    date: Optional[str] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class LessonResponse(BaseModel):
    id: str
    student_id: str
    date: str
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class PaymentUpdate(BaseModel):
    paid: bool
    paid_date: Optional[str] = None
    amount: Optional[float] = None
    notes: Optional[str] = None


class PaymentWeekResponse(BaseModel):
    id: Optional[str] = None
    week: int
    week_start: str
    label: str
    paid: bool
    paid_date: Optional[str] = None
    amount: Optional[float] = None
    notes: Optional[str] = None
    lesson_week: bool = True


class TravelFeeResponse(BaseModel):
    id: Optional[str] = None
    paid: bool
    paid_date: Optional[str] = None
    amount: Optional[float] = None
    notes: Optional[str] = None


class MonthPaymentsResponse(BaseModel):
    month: str
    weeks: list[PaymentWeekResponse]
    paid_count: int
    total_weeks: int
    travel_fee: Optional[TravelFeeResponse] = None


class NoteCreate(BaseModel):
    date: str
    note: str


class NoteUpdate(BaseModel):
    date: Optional[str] = None
    note: Optional[str] = None


class NoteResponse(BaseModel):
    id: str
    student_id: str
    date: str
    note: str


class LessonPlanUpdate(BaseModel):
    scheduled_date: Optional[str] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None


class LessonPlanResponse(BaseModel):
    id: str
    student_id: str
    scheduled_date: Optional[str] = None
    taught: Optional[str] = None
    homework: Optional[str] = None
    notes: Optional[str] = None
    updated_at: str
