from typing import Optional

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from database import get_connection
from routers.student_access import ensure_student_active
from schemas import LessonPlanResponse, LessonPlanUpdate

router = APIRouter(tags=["lesson_plans"])


def row_to_plan(row) -> LessonPlanResponse:
    return LessonPlanResponse(
        id=row["id"],
        student_id=row["student_id"],
        scheduled_date=row["scheduled_date"],
        taught=row["taught"],
        homework=row["homework"],
        notes=row["notes"],
        updated_at=row["updated_at"],
    )


def ensure_student_exists(conn, student_id: str) -> None:
    row = conn.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found")


@router.get(
    "/api/students/{student_id}/lesson-plan",
    response_model=Optional[LessonPlanResponse],
)
def get_lesson_plan(student_id: str):
    with get_connection() as conn:
        ensure_student_exists(conn, student_id)
        row = conn.execute(
            "SELECT * FROM lesson_plans WHERE student_id = ?", (student_id,)
        ).fetchone()
    if not row:
        return None
    return row_to_plan(row)


@router.put(
    "/api/students/{student_id}/lesson-plan",
    response_model=LessonPlanResponse,
)
def upsert_lesson_plan(student_id: str, body: LessonPlanUpdate):
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    with get_connection() as conn:
        ensure_student_active(conn, student_id)
        existing = conn.execute(
            "SELECT * FROM lesson_plans WHERE student_id = ?", (student_id,)
        ).fetchone()

        if existing:
            scheduled_date = (
                body.scheduled_date.isoformat() if body.scheduled_date is not None
                else None
                if "scheduled_date" in body.model_fields_set
                else existing["scheduled_date"]
            )
            taught = body.taught if "taught" in body.model_fields_set else existing["taught"]
            homework = body.homework if "homework" in body.model_fields_set else existing["homework"]
            notes = body.notes if "notes" in body.model_fields_set else existing["notes"]

            conn.execute(
                """UPDATE lesson_plans
                   SET scheduled_date = ?, taught = ?, homework = ?, notes = ?, updated_at = ?
                   WHERE student_id = ?""",
                (scheduled_date, taught, homework, notes, now, student_id),
            )
            plan_id = existing["id"]
        else:
            plan_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO lesson_plans (
                       id, student_id, scheduled_date, taught, homework, notes, updated_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    plan_id,
                    student_id,
                    body.scheduled_date.isoformat() if body.scheduled_date else None,
                    body.taught,
                    body.homework,
                    body.notes,
                    now,
                ),
            )

        conn.commit()
        row = conn.execute(
            "SELECT * FROM lesson_plans WHERE id = ?", (plan_id,)
        ).fetchone()

    return row_to_plan(row)


@router.delete("/api/students/{student_id}/lesson-plan", status_code=204)
def delete_lesson_plan(student_id: str):
    with get_connection() as conn:
        ensure_student_active(conn, student_id)
        existing = conn.execute(
            "SELECT id FROM lesson_plans WHERE student_id = ?", (student_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Lesson plan not found")
        conn.execute("DELETE FROM lesson_plans WHERE student_id = ?", (student_id,))
        conn.commit()
