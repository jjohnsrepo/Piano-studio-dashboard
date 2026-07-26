"""Application services shared by local agent integrations.

The functions in this module deliberately return JSON-serializable dictionaries.
That keeps them easy to expose through MCP while leaving the transport layer out
of the studio's database and scheduling logic.
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from database import (
    get_connection,
    get_schedule_anchors,
    is_lesson_week,
    lesson_date_for_week,
    studio_today,
    week_def_for_date,
)


def _normalized_name(value: str) -> str:
    return " ".join(value.split()).casefold()


def _clean_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _parse_date(value: Optional[str], field_name: str, default: Optional[date] = None) -> date:
    if value is None:
        if default is not None:
            return default
        raise ValueError(f"{field_name} is required")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format") from exc


def _student_summary(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
    }


def _resolve_student(conn, requested_name: str) -> dict[str, Any]:
    """Resolve an exact full name or a unique first name without fuzzy writes."""
    normalized = _normalized_name(requested_name)
    if not normalized:
        return {
            "status": "not_found",
            "message": "A student name is required.",
            "candidates": [],
        }

    rows = conn.execute("SELECT * FROM students ORDER BY name").fetchall()
    exact = [row for row in rows if _normalized_name(row["name"]) == normalized]
    if len(exact) == 1:
        return {"status": "found", "student": exact[0], "matched_by": "full_name"}
    if len(exact) > 1:
        return {
            "status": "ambiguous",
            "message": f'More than one student is named "{requested_name}".',
            "candidates": [_student_summary(row) for row in exact],
        }

    # A unique first name is convenient in speech while still refusing to guess
    # when two students share it.
    first_name_matches = [
        row
        for row in rows
        if _normalized_name(row["name"]).split()[0] == normalized
    ]
    if len(first_name_matches) == 1:
        return {
            "status": "found",
            "student": first_name_matches[0],
            "matched_by": "unique_first_name",
        }
    if len(first_name_matches) > 1:
        return {
            "status": "ambiguous",
            "message": f'More than one student has the first name "{requested_name}".',
            "candidates": [_student_summary(row) for row in first_name_matches],
        }

    suggestions = [
        _student_summary(row)
        for row in rows
        if normalized in _normalized_name(row["name"])
    ][:5]
    return {
        "status": "not_found",
        "message": f'No student matched "{requested_name}". No changes were made.',
        "candidates": suggestions,
    }


def record_lesson_and_plan_next(
    student_name: str,
    next_lesson_date: str,
    taught: Optional[str] = None,
    homework_assigned: Optional[str] = None,
    planned_teaching: Optional[str] = None,
    lesson_date: Optional[str] = None,
    lesson_notes: Optional[str] = None,
    planned_homework: Optional[str] = None,
    plan_notes: Optional[str] = None,
) -> dict[str, Any]:
    """Atomically archive a completed lesson and replace the next lesson plan."""
    try:
        completed_on = _parse_date(lesson_date, "lesson_date", default=studio_today())
        scheduled_for = _parse_date(next_lesson_date, "next_lesson_date")
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}

    if scheduled_for <= completed_on:
        return {
            "status": "validation_error",
            "message": "next_lesson_date must be after lesson_date",
        }

    taught = _clean_text(taught)
    homework_assigned = _clean_text(homework_assigned)
    lesson_notes = _clean_text(lesson_notes)
    planned_teaching = _clean_text(planned_teaching)
    planned_homework = _clean_text(planned_homework)
    plan_notes = _clean_text(plan_notes)

    if not any((taught, homework_assigned, lesson_notes)):
        return {
            "status": "validation_error",
            "message": "Provide at least one completed-lesson detail: taught, homework_assigned, or lesson_notes.",
        }

    with get_connection() as conn:
        resolution = _resolve_student(conn, student_name)
        if resolution["status"] != "found":
            return resolution

        student = resolution["student"]
        existing_lessons = conn.execute(
            "SELECT * FROM lessons WHERE student_id = ? AND date = ? ORDER BY id",
            (student["id"], completed_on.isoformat()),
        ).fetchall()

        matching_lesson = next(
            (
                row
                for row in existing_lessons
                if row["taught"] == taught
                and row["homework"] == homework_assigned
                and row["notes"] == lesson_notes
            ),
            None,
        )

        if existing_lessons and matching_lesson is None:
            return {
                "status": "conflict",
                "message": (
                    f'{student["name"]} already has a different lesson recorded on '
                    f"{completed_on.isoformat()}. No changes were made."
                ),
                "student": _student_summary(student),
                "existing_lessons": [
                    {
                        "id": row["id"],
                        "date": row["date"],
                        "taught": row["taught"],
                        "homework": row["homework"],
                        "notes": row["notes"],
                    }
                    for row in existing_lessons
                ],
            }

        lesson_was_existing = matching_lesson is not None
        if matching_lesson is None:
            lesson_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO lessons (id, student_id, date, taught, homework, notes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    lesson_id,
                    student["id"],
                    completed_on.isoformat(),
                    taught,
                    homework_assigned,
                    lesson_notes,
                ),
            )
        else:
            lesson_id = matching_lesson["id"]

        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        plan_id = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO lesson_plans (
                   id, student_id, scheduled_date, taught, homework, notes, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(student_id) DO UPDATE SET
                   scheduled_date = excluded.scheduled_date,
                   taught = excluded.taught,
                   homework = excluded.homework,
                   notes = excluded.notes,
                   updated_at = excluded.updated_at""",
            (
                plan_id,
                student["id"],
                scheduled_for.isoformat(),
                planned_teaching,
                planned_homework,
                plan_notes,
                now,
            ),
        )
        plan = conn.execute(
            "SELECT * FROM lesson_plans WHERE student_id = ?", (student["id"],)
        ).fetchone()
        conn.commit()

    return {
        "status": "already_recorded" if lesson_was_existing else "success",
        "message": (
            "The matching completed lesson already existed; the next plan was updated."
            if lesson_was_existing
            else "The completed lesson was recorded and the next lesson plan was saved."
        ),
        "student": _student_summary(student),
        "name_match": resolution["matched_by"],
        "completed_lesson": {
            "id": lesson_id,
            "date": completed_on.isoformat(),
            "taught": taught,
            "homework": homework_assigned,
            "notes": lesson_notes,
        },
        "next_lesson_plan": {
            "id": plan["id"],
            "scheduled_date": plan["scheduled_date"],
            "taught": plan["taught"],
            "homework": plan["homework"],
            "notes": plan["notes"],
        },
    }


def _week_context(reference_date: Optional[str]) -> tuple[date, date, date]:
    reference = _parse_date(reference_date, "reference_date", default=studio_today())
    week_start = reference - timedelta(days=reference.weekday())
    return reference, week_start, week_start + timedelta(days=6)


def _scheduled_students_for_week(conn, week_start: date) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM students ORDER BY name").fetchall()
    scheduled = []
    for row in rows:
        first_lesson_date = row["first_lesson_date"]
        if not first_lesson_date:
            continue
        lesson_interval = row["lesson_interval"] or "weekly"
        anchors = get_schedule_anchors(conn, row["id"], first_lesson_date)
        if not is_lesson_week(
            week_start,
            first_lesson_date,
            lesson_interval,
            anchors,
        ):
            continue
        lesson_date = lesson_date_for_week(week_start, first_lesson_date, anchors)
        scheduled.append(
            {
                "id": row["id"],
                "name": row["name"],
                "lesson_date": lesson_date.isoformat(),
                "lesson_length": row["lesson_length"],
                "rate": row["rate"],
                "lesson_interval": lesson_interval,
            }
        )
    return sorted(scheduled, key=lambda item: (item["lesson_date"], item["name"].casefold()))


def list_lessons_this_week(reference_date: Optional[str] = None) -> dict[str, Any]:
    """List students scheduled during the Monday-Sunday week."""
    try:
        reference, week_start, week_end = _week_context(reference_date)
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}

    with get_connection() as conn:
        students = _scheduled_students_for_week(conn, week_start)
    return {
        "status": "success",
        "reference_date": reference.isoformat(),
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "count": len(students),
        "students": students,
    }


def _payment_for_week(conn, student_id: str, year: int, month: str, week_meta: dict):
    row = conn.execute(
        "SELECT * FROM payments WHERE student_id = ? AND week_start = ?",
        (student_id, week_meta["week_start"]),
    ).fetchone()
    if row is not None:
        return row
    return conn.execute(
        """SELECT * FROM payments
           WHERE student_id = ? AND year = ? AND month = ? AND week = ?""",
        (student_id, year, month, week_meta["week"]),
    ).fetchone()


def list_unpaid_students_this_week(reference_date: Optional[str] = None) -> dict[str, Any]:
    """List scheduled students whose weekly tuition is not marked paid."""
    try:
        reference, week_start, week_end = _week_context(reference_date)
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}

    week_info = week_def_for_date(reference)
    if week_info is None:
        return {
            "status": "error",
            "message": "Could not determine the billing week for reference_date.",
        }
    year, month, week_meta = week_info

    with get_connection() as conn:
        scheduled = _scheduled_students_for_week(conn, week_start)
        unpaid = []
        for student in scheduled:
            payment = _payment_for_week(conn, student["id"], year, month, week_meta)
            if payment is not None and bool(payment["paid"]):
                continue
            unpaid.append(
                {
                    **student,
                    "amount": (
                        payment["amount"]
                        if payment is not None and payment["amount"] is not None
                        else student["rate"]
                    ),
                    "payment_record_exists": payment is not None,
                    "overdue_as_of_reference_date": date.fromisoformat(student["lesson_date"])
                    <= reference,
                }
            )

    return {
        "status": "success",
        "reference_date": reference.isoformat(),
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "definition": "Scheduled this Monday-Sunday week and not marked paid for that week.",
        "count": len(unpaid),
        "students": unpaid,
    }
