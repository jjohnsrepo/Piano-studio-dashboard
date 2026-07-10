import uuid
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from database import (
    due_weeks_up_to,
    get_connection,
    get_student_schedule_context,
    is_lesson_week,
    is_week_paid,
    week_def_for_date,
)
from schemas import StudentCreate, StudentResponse, StudentUpdate

router = APIRouter(prefix="/api/students", tags=["students"])


def student_interval(row) -> str:
    return row["lesson_interval"] if row["lesson_interval"] else "weekly"


def student_sort_key(name: str) -> tuple[str, str]:
    parts = name.strip().split()
    if not parts:
        return ("", "")
    return (parts[-1].casefold(), parts[0].casefold())


def compute_next_lesson_date(
    conn,
    student_id: str,
    first_lesson_date: Optional[str],
    lesson_interval: str = "weekly",
) -> Optional[str]:
    plan = conn.execute(
        "SELECT scheduled_date FROM lesson_plans WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if plan and plan["scheduled_date"]:
        return plan["scheduled_date"]

    if not first_lesson_date:
        return None

    today = date.today()
    last = conn.execute(
        "SELECT date FROM lessons WHERE student_id = ? ORDER BY date DESC LIMIT 1",
        (student_id,),
    ).fetchone()

    last_lesson_date = last["date"] if last else None

    current_week_start = today - timedelta(days=today.weekday())
    for week_offset in range(104):
        week_start = current_week_start + timedelta(weeks=week_offset)
        if not is_lesson_week(
            week_start,
            first_lesson_date,
            lesson_interval,
            last_lesson_date=last_lesson_date,
        ):
            continue
        lesson_date = week_start + timedelta(
            days=date.fromisoformat(last_lesson_date or first_lesson_date).weekday()
        )
        if lesson_date >= today:
            return lesson_date.isoformat()

    return None


def compute_has_overdue_payments(
    conn,
    student_id: str,
    first_lesson_date: Optional[str],
    lesson_interval: str = "weekly",
) -> bool:
    if not first_lesson_date:
        return False

    scheduled_date, last_lesson_date = get_student_schedule_context(conn, student_id)
    today = date.today()

    if scheduled_date:
        lesson_date = date.fromisoformat(scheduled_date)
    else:
        next_iso = compute_next_lesson_date(
            conn, student_id, first_lesson_date, lesson_interval
        )
        if not next_iso:
            return False
        lesson_date = date.fromisoformat(next_iso)

    billing_week_start = lesson_date - timedelta(days=lesson_date.weekday())
    prior_through = min(billing_week_start - timedelta(days=1), today)

    for year, month, week_def in due_weeks_up_to(
        first_lesson_date,
        through=prior_through,
        lesson_interval=lesson_interval,
        scheduled_date=scheduled_date,
        last_lesson_date=last_lesson_date,
    ):
        week_end = date.fromisoformat(week_def["week_end"])
        if week_end >= today:
            continue
        if not is_week_paid(conn, student_id, year, month, week_def):
            return True

    lesson_ref_date = last_lesson_date or first_lesson_date
    lesson_weekday = date.fromisoformat(lesson_ref_date).weekday()
    current_week_start = today - timedelta(days=today.weekday())
    current_lesson_date = current_week_start + timedelta(days=lesson_weekday)

    if current_lesson_date <= today and is_lesson_week(
        current_week_start, first_lesson_date, lesson_interval,
        scheduled_date, last_lesson_date
    ):
        week_info = week_def_for_date(today)
        if week_info:
            year, month, week_def = week_info
            if not is_week_paid(conn, student_id, year, month, week_def):
                return True
    return False


def row_to_student(
    row,
    next_lesson_date: Optional[str] = None,
    has_overdue_payments: Optional[bool] = None,
) -> StudentResponse:
    return StudentResponse(
        id=row["id"],
        name=row["name"],
        age=row["age"],
        parent_name=row["parent_name"],
        first_lesson_date=row["first_lesson_date"],
        next_lesson_date=next_lesson_date,
        rate=row["rate"],
        lesson_length=row["lesson_length"],
        out_of_teaching_range=bool(row["out_of_teaching_range"]),
        travel_fee_amount=row["travel_fee_amount"],
        lesson_interval=student_interval(row),
        has_overdue_payments=has_overdue_payments if has_overdue_payments is not None else False,
    )


@router.get("", response_model=list[StudentResponse])
def list_students(search: Optional[str] = Query(None)):
    with get_connection() as conn:
        if search:
            rows = conn.execute(
                "SELECT * FROM students WHERE name LIKE ?",
                (f"%{search}%",),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM students").fetchall()
        rows = sorted(rows, key=lambda r: student_sort_key(r["name"]))
        return [
            row_to_student(
                r,
                compute_next_lesson_date(
                    conn, r["id"], r["first_lesson_date"], student_interval(r)
                ),
                compute_has_overdue_payments(
                    conn, r["id"], r["first_lesson_date"], student_interval(r)
                ),
            )
            for r in rows
        ]


@router.post("", response_model=StudentResponse, status_code=201)
def create_student(body: StudentCreate):
    student_id = str(uuid.uuid4())
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO students (
                   id, name, age, parent_name, first_lesson_date,
                   rate, lesson_length, out_of_teaching_range, travel_fee_amount,
                   lesson_interval
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                student_id,
                body.name,
                body.age,
                body.parent_name,
                body.first_lesson_date,
                body.rate,
                body.lesson_length,
                1 if body.out_of_teaching_range else 0,
                body.travel_fee_amount,
                body.lesson_interval,
            ),
        )
        if body.additional_notes and body.additional_notes.strip():
            note_id = str(uuid.uuid4())
            note_date = body.first_lesson_date or date.today().isoformat()
            conn.execute(
                "INSERT INTO student_notes (id, student_id, date, note) VALUES (?, ?, ?, ?)",
                (note_id, student_id, note_date, body.additional_notes.strip()),
            )
        conn.commit()
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        return row_to_student(
            row,
            compute_next_lesson_date(
                conn, student_id, row["first_lesson_date"], student_interval(row)
            ),
            compute_has_overdue_payments(
                conn, student_id, row["first_lesson_date"], student_interval(row)
            ),
        )


@router.get("/{student_id}", response_model=StudentResponse)
def get_student(student_id: str):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Student not found")
        return row_to_student(
            row,
            compute_next_lesson_date(
                conn, student_id, row["first_lesson_date"], student_interval(row)
            ),
            compute_has_overdue_payments(
                conn, student_id, row["first_lesson_date"], student_interval(row)
            ),
        )


@router.put("/{student_id}", response_model=StudentResponse)
def update_student(student_id: str, body: StudentUpdate):
    with get_connection() as conn:
        existing = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Student not found")

        name = body.name if body.name is not None else existing["name"]
        age = body.age if body.age is not None else existing["age"]
        parent_name = body.parent_name if body.parent_name is not None else existing["parent_name"]
        first_lesson_date = (
            body.first_lesson_date
            if body.first_lesson_date is not None
            else existing["first_lesson_date"]
        )
        rate = body.rate if "rate" in body.model_fields_set else existing["rate"]
        lesson_length = (
            body.lesson_length
            if "lesson_length" in body.model_fields_set
            else existing["lesson_length"]
        )
        out_of_teaching_range = (
            body.out_of_teaching_range
            if "out_of_teaching_range" in body.model_fields_set
            else bool(existing["out_of_teaching_range"])
        )
        travel_fee_amount = (
            body.travel_fee_amount
            if "travel_fee_amount" in body.model_fields_set
            else existing["travel_fee_amount"]
        )
        lesson_interval = (
            body.lesson_interval
            if "lesson_interval" in body.model_fields_set
            else student_interval(existing)
        )

        conn.execute(
            """UPDATE students SET name = ?, age = ?, parent_name = ?, first_lesson_date = ?,
               rate = ?, lesson_length = ?, out_of_teaching_range = ?, travel_fee_amount = ?,
               lesson_interval = ?
               WHERE id = ?""",
            (
                name,
                age,
                parent_name,
                first_lesson_date,
                rate,
                lesson_length,
                1 if out_of_teaching_range else 0,
                travel_fee_amount,
                lesson_interval,
                student_id,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        return row_to_student(
            row,
            compute_next_lesson_date(
                conn, student_id, row["first_lesson_date"], student_interval(row)
            ),
            compute_has_overdue_payments(
                conn, student_id, row["first_lesson_date"], student_interval(row)
            ),
        )


@router.delete("/{student_id}", status_code=204)
def delete_student(student_id: str):
    with get_connection() as conn:
        existing = conn.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Student not found")
        conn.execute("DELETE FROM student_notes WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM lesson_plans WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM travel_fees WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM payments WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM lessons WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
