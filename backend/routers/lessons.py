import uuid

from fastapi import APIRouter, HTTPException

from database import get_connection
from schemas import LessonCreate, LessonResponse, LessonUpdate

router = APIRouter(tags=["lessons"])


def row_to_lesson(row) -> LessonResponse:
    return LessonResponse(
        id=row["id"],
        student_id=row["student_id"],
        date=row["date"],
        taught=row["taught"],
        homework=row["homework"],
        notes=row["notes"],
    )


def ensure_student_exists(conn, student_id: str) -> None:
    row = conn.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found")


@router.get("/api/students/{student_id}/lessons", response_model=list[LessonResponse])
def list_lessons(student_id: str):
    with get_connection() as conn:
        ensure_student_exists(conn, student_id)
        rows = conn.execute(
            "SELECT * FROM lessons WHERE student_id = ? ORDER BY date DESC",
            (student_id,),
        ).fetchall()
    return [row_to_lesson(r) for r in rows]


@router.post("/api/students/{student_id}/lessons", response_model=LessonResponse, status_code=201)
def create_lesson(student_id: str, body: LessonCreate):
    lesson_id = str(uuid.uuid4())
    with get_connection() as conn:
        ensure_student_exists(conn, student_id)
        conn.execute(
            """INSERT INTO lessons (id, student_id, date, taught, homework, notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (lesson_id, student_id, body.date.isoformat(), body.taught, body.homework, body.notes),
        )
        if body.clear_plan:
            conn.execute("DELETE FROM lesson_plans WHERE student_id = ?", (student_id,))
        conn.commit()
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    return row_to_lesson(row)


@router.put("/api/lessons/{lesson_id}", response_model=LessonResponse)
def update_lesson(lesson_id: str, body: LessonUpdate):
    with get_connection() as conn:
        existing = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Lesson not found")

        date_val = (
            body.date.isoformat() if body.date is not None else None
            if "date" in body.model_fields_set else existing["date"]
        )
        taught = body.taught if "taught" in body.model_fields_set else existing["taught"]
        homework = body.homework if "homework" in body.model_fields_set else existing["homework"]
        notes = body.notes if "notes" in body.model_fields_set else existing["notes"]

        conn.execute(
            """UPDATE lessons SET date = ?, taught = ?, homework = ?, notes = ?
               WHERE id = ?""",
            (date_val, taught, homework, notes, lesson_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    return row_to_lesson(row)


@router.delete("/api/lessons/{lesson_id}", status_code=204)
def delete_lesson(lesson_id: str):
    with get_connection() as conn:
        existing = conn.execute("SELECT id FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Lesson not found")
        conn.execute("DELETE FROM lessons WHERE id = ?", (lesson_id,))
        conn.commit()
