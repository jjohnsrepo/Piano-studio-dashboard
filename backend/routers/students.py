import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from database import (
    get_connection,
    get_scheduled_lesson_date,
    has_overdue_payments,
    studio_today,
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


def compute_next_lesson_date(conn, student_id: str) -> Optional[str]:
    scheduled = get_scheduled_lesson_date(conn, student_id)
    return scheduled.isoformat() if scheduled else None


def compute_has_overdue_payments(conn, student_id: str) -> bool:
    return has_overdue_payments(conn, student_id)


def row_to_student(
    row,
    next_lesson_date: Optional[str] = None,
    has_overdue_payments: Optional[bool] = None,
) -> StudentResponse:
    next_lesson_overdue = bool(
        next_lesson_date and date.fromisoformat(next_lesson_date) < studio_today()
    )
    return StudentResponse(
        id=row["id"],
        name=row["name"],
        age=row["age"],
        parent_name=row["parent_name"],
        first_lesson_date=row["first_lesson_date"],
        next_lesson_date=next_lesson_date,
        next_lesson_overdue=next_lesson_overdue,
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
                compute_next_lesson_date(conn, r["id"]),
                compute_has_overdue_payments(conn, r["id"]),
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
                body.first_lesson_date.isoformat() if body.first_lesson_date else None,
                body.rate,
                body.lesson_length,
                1 if body.out_of_teaching_range else 0,
                body.travel_fee_amount,
                body.lesson_interval,
            ),
        )
        if body.additional_notes and body.additional_notes.strip():
            note_id = str(uuid.uuid4())
            note_date = (body.first_lesson_date or studio_today()).isoformat()
            conn.execute(
                "INSERT INTO student_notes (id, student_id, date, note) VALUES (?, ?, ?, ?)",
                (note_id, student_id, note_date, body.additional_notes.strip()),
            )
        conn.commit()
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        return row_to_student(
            row,
            compute_next_lesson_date(conn, student_id),
            compute_has_overdue_payments(conn, student_id),
        )


@router.get("/{student_id}", response_model=StudentResponse)
def get_student(student_id: str):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Student not found")
        return row_to_student(
            row,
            compute_next_lesson_date(conn, student_id),
            compute_has_overdue_payments(conn, student_id),
        )


@router.put("/{student_id}", response_model=StudentResponse)
def update_student(student_id: str, body: StudentUpdate):
    with get_connection() as conn:
        existing = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Student not found")

        name = body.name if "name" in body.model_fields_set else existing["name"]
        age = body.age if "age" in body.model_fields_set else existing["age"]
        parent_name = body.parent_name if "parent_name" in body.model_fields_set else existing["parent_name"]
        first_lesson_date = (
            body.first_lesson_date.isoformat() if body.first_lesson_date is not None
            else None
            if "first_lesson_date" in body.model_fields_set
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
            compute_next_lesson_date(conn, student_id),
            compute_has_overdue_payments(conn, student_id),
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
