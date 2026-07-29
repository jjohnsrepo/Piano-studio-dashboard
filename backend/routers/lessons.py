import uuid

from fastapi import APIRouter, HTTPException

from database import get_connection
from routers.student_access import ensure_related_student_active, ensure_student_active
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
        ensure_student_active(conn, student_id)
        plan = conn.execute(
            "SELECT * FROM lesson_plans WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        consumes_plan = bool(
            plan
            and plan["scheduled_date"]
            and plan["scheduled_date"] == body.date.isoformat()
        )
        taught = (
            plan["taught"]
            if consumes_plan and "taught" not in body.model_fields_set
            else body.taught
        )
        homework = (
            plan["homework"]
            if consumes_plan and "homework" not in body.model_fields_set
            else body.homework
        )
        notes = (
            plan["notes"]
            if consumes_plan and "notes" not in body.model_fields_set
            else body.notes
        )
        conn.execute(
            """INSERT INTO lessons (id, student_id, date, taught, homework, notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (lesson_id, student_id, body.date.isoformat(), taught, homework, notes),
        )
        if consumes_plan or body.clear_plan:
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
        ensure_related_student_active(conn, "lessons", lesson_id, "Lesson")

        date_val = (
            body.date.isoformat()
            if "date" in body.model_fields_set
            else existing["date"]
        )
        plan = conn.execute(
            "SELECT * FROM lesson_plans WHERE student_id = ?",
            (existing["student_id"],),
        ).fetchone()
        consumes_plan = bool(
            plan
            and plan["scheduled_date"]
            and plan["scheduled_date"] == date_val
        )

        def resolve_detail(field: str):
            if field in body.model_fields_set:
                return getattr(body, field)
            if existing[field] not in (None, ""):
                return existing[field]
            if consumes_plan:
                return plan[field]
            return existing[field]

        taught = resolve_detail("taught")
        homework = resolve_detail("homework")
        notes = resolve_detail("notes")

        conn.execute(
            """UPDATE lessons SET date = ?, taught = ?, homework = ?, notes = ?
               WHERE id = ?""",
            (date_val, taught, homework, notes, lesson_id),
        )
        if consumes_plan:
            conn.execute(
                "DELETE FROM lesson_plans WHERE student_id = ?",
                (existing["student_id"],),
            )
        conn.commit()
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    return row_to_lesson(row)


@router.delete("/api/lessons/{lesson_id}", status_code=204)
def delete_lesson(lesson_id: str):
    with get_connection() as conn:
        ensure_related_student_active(conn, "lessons", lesson_id, "Lesson")
        conn.execute("DELETE FROM lessons WHERE id = ?", (lesson_id,))
        conn.commit()
