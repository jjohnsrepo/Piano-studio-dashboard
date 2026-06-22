import uuid
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from database import MONTHS, get_connection, weeks_for_month
from schemas import StudentCreate, StudentResponse, StudentUpdate

router = APIRouter(prefix="/api/students", tags=["students"])


def compute_next_lesson_date(
    conn,
    student_id: str,
    first_lesson_date: Optional[str],
) -> Optional[str]:
    plan = conn.execute(
        "SELECT scheduled_date FROM lesson_plans WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if plan and plan["scheduled_date"]:
        return plan["scheduled_date"]

    today = date.today()
    last = conn.execute(
        "SELECT date FROM lessons WHERE student_id = ? ORDER BY date DESC LIMIT 1",
        (student_id,),
    ).fetchone()

    anchor = None
    if last:
        anchor = date.fromisoformat(last["date"])
    elif first_lesson_date:
        anchor = date.fromisoformat(first_lesson_date)

    if anchor is None:
        return None

    next_date = anchor
    while next_date <= today:
        next_date += timedelta(days=7)
    return next_date.isoformat()


def current_week_start() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


def compute_current_week_paid(conn, student_id: str) -> bool:
    ws = current_week_start()
    week_start = ws.isoformat()
    row = conn.execute(
        "SELECT paid FROM payments WHERE student_id = ? AND week_start = ?",
        (student_id, week_start),
    ).fetchone()
    if row is not None:
        return bool(row["paid"])
    month_name = MONTHS[ws.month - 1]
    weeks = weeks_for_month(ws.year, month_name)
    week_meta = next((w for w in weeks if w["week_start"] == week_start), None)
    if not week_meta:
        return False
    row = conn.execute(
        """SELECT paid FROM payments
           WHERE student_id = ? AND year = ? AND month = ? AND week = ?""",
        (student_id, ws.year, month_name, week_meta["week"]),
    ).fetchone()
    return bool(row and row["paid"])


def row_to_student(
    row,
    next_lesson_date: Optional[str] = None,
    current_week_paid: Optional[bool] = None,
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
        current_week_paid=current_week_paid if current_week_paid is not None else False,
    )


@router.get("", response_model=list[StudentResponse])
def list_students(search: Optional[str] = Query(None)):
    with get_connection() as conn:
        if search:
            rows = conn.execute(
                "SELECT * FROM students WHERE name LIKE ? ORDER BY name COLLATE NOCASE",
                (f"%{search}%",),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM students ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [
            row_to_student(
                r,
                compute_next_lesson_date(conn, r["id"], r["first_lesson_date"]),
                compute_current_week_paid(conn, r["id"]),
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
                   rate, lesson_length, out_of_teaching_range
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                student_id,
                body.name,
                body.age,
                body.parent_name,
                body.first_lesson_date,
                body.rate,
                body.lesson_length,
                1 if body.out_of_teaching_range else 0,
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
            compute_next_lesson_date(conn, student_id, row["first_lesson_date"]),
            compute_current_week_paid(conn, student_id),
        )


@router.get("/{student_id}", response_model=StudentResponse)
def get_student(student_id: str):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Student not found")
        return row_to_student(
            row,
            compute_next_lesson_date(conn, student_id, row["first_lesson_date"]),
            compute_current_week_paid(conn, student_id),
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

        conn.execute(
            """UPDATE students SET name = ?, age = ?, parent_name = ?, first_lesson_date = ?,
               rate = ?, lesson_length = ?, out_of_teaching_range = ?
               WHERE id = ?""",
            (
                name,
                age,
                parent_name,
                first_lesson_date,
                rate,
                lesson_length,
                1 if out_of_teaching_range else 0,
                student_id,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        return row_to_student(
            row,
            compute_next_lesson_date(conn, student_id, row["first_lesson_date"]),
            compute_current_week_paid(conn, student_id),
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
