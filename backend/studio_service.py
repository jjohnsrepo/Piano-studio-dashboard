"""Application services exposed to trusted local agent integrations."""

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from pydantic import ValidationError

from database import (
    due_weeks_up_to,
    get_connection,
    get_schedule_anchors,
    is_lesson_week,
    is_week_paid,
    lesson_date_for_week,
    studio_today,
    week_def_for_date,
)
from schemas import StudentUpdate

MAX_DATE_RANGE_DAYS = 366
STUDENT_CLEARABLE_FIELDS = {
    "age",
    "parent_name",
    "first_lesson_date",
    "rate",
    "lesson_length",
    "travel_fee_amount",
}
LESSON_PLAN_CLEARABLE_FIELDS = {"scheduled_date", "taught", "homework", "notes"}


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
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format") from exc


def _student_sort_key(name: str) -> tuple[str, str]:
    parts = name.strip().split()
    if not parts:
        return ("", "")
    return (parts[-1].casefold(), parts[0].casefold())


def _get_student_row(conn, student_id: str):
    return conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()


def _student_summary(row) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"]}


def _student_interval(row) -> str:
    return row["lesson_interval"] or "weekly"


def _compute_next_lesson_date(conn, row) -> Optional[str]:
    plan = conn.execute(
        "SELECT scheduled_date FROM lesson_plans WHERE student_id = ?", (row["id"],)
    ).fetchone()
    if plan and plan["scheduled_date"]:
        return plan["scheduled_date"]
    if not row["first_lesson_date"]:
        return None

    today = studio_today()
    anchors = get_schedule_anchors(conn, row["id"], row["first_lesson_date"])
    current_week_start = today - timedelta(days=today.weekday())
    for week_offset in range(104):
        week_start = current_week_start + timedelta(weeks=week_offset)
        if not is_lesson_week(
            week_start,
            row["first_lesson_date"],
            _student_interval(row),
            anchors,
        ):
            continue
        lesson_date = lesson_date_for_week(
            week_start, row["first_lesson_date"], anchors
        )
        if lesson_date >= today:
            return lesson_date.isoformat()
    return None


def _compute_has_overdue_payments(conn, row) -> bool:
    first_lesson_date = row["first_lesson_date"]
    if not first_lesson_date:
        return False

    today = studio_today()
    anchors = get_schedule_anchors(conn, row["id"], first_lesson_date)
    for year, month, week_meta in due_weeks_up_to(
        first_lesson_date,
        through=today - timedelta(days=1),
        lesson_interval=_student_interval(row),
        anchors=anchors,
    ):
        lesson_date = lesson_date_for_week(
            date.fromisoformat(week_meta["week_start"]), first_lesson_date, anchors
        )
        if lesson_date < today and not is_week_paid(
            conn, row["id"], year, month, week_meta
        ):
            return True

    current_week_start = today - timedelta(days=today.weekday())
    if is_lesson_week(
        current_week_start,
        first_lesson_date,
        _student_interval(row),
        anchors,
    ):
        lesson_date = lesson_date_for_week(
            current_week_start, first_lesson_date, anchors
        )
        week_info = week_def_for_date(today)
        if lesson_date <= today and week_info:
            year, month, week_meta = week_info
            if not is_week_paid(conn, row["id"], year, month, week_meta):
                return True
    return False


def _student_profile(conn, row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "age": row["age"],
        "parent_name": row["parent_name"],
        "first_lesson_date": row["first_lesson_date"],
        "next_lesson_date": _compute_next_lesson_date(conn, row),
        "rate": row["rate"],
        "lesson_length": row["lesson_length"],
        "out_of_teaching_range": bool(row["out_of_teaching_range"]),
        "has_overdue_payments": _compute_has_overdue_payments(conn, row),
        "travel_fee_amount": row["travel_fee_amount"],
        "lesson_interval": _student_interval(row),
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


def search_students(query: Optional[str] = None, limit: int = 25) -> dict[str, Any]:
    if not 1 <= limit <= 100:
        return {
            "status": "validation_error",
            "message": "limit must be between 1 and 100",
        }
    normalized = _normalized_name(query or "")
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM students").fetchall()
        if normalized:
            rows = [
                row
                for row in rows
                if normalized in _normalized_name(row["name"])
                or normalized in _normalized_name(row["parent_name"] or "")
            ]
        rows = sorted(rows, key=lambda row: _student_sort_key(row["name"]))[:limit]
        results = [
            {
                "id": row["id"],
                "name": row["name"],
                "parent_name": row["parent_name"],
                "next_lesson_date": _compute_next_lesson_date(conn, row),
                "rate": row["rate"],
                "lesson_length": row["lesson_length"],
                "lesson_interval": _student_interval(row),
            }
            for row in rows
        ]
    return {
        "status": "success",
        "query": query,
        "count": len(results),
        "students": results,
    }


def get_student(student_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        row = _get_student_row(conn, student_id)
        if row is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        profile = _student_profile(conn, row)
    return {"status": "success", "student": profile}


def update_student(
    student_id: str,
    name: Optional[str] = None,
    age: Optional[int] = None,
    parent_name: Optional[str] = None,
    first_lesson_date: Optional[str] = None,
    rate: Optional[float] = None,
    lesson_length: Optional[int] = None,
    out_of_teaching_range: Optional[bool] = None,
    travel_fee_amount: Optional[float] = None,
    lesson_interval: Optional[str] = None,
    clear_fields: Optional[list[str]] = None,
) -> dict[str, Any]:
    clear_set = set(clear_fields or [])
    invalid_clear = clear_set - STUDENT_CLEARABLE_FIELDS
    if invalid_clear:
        return {
            "status": "validation_error",
            "message": f"Fields cannot be cleared: {', '.join(sorted(invalid_clear))}",
        }

    supplied = {
        key: value
        for key, value in {
            "name": name,
            "age": age,
            "parent_name": parent_name,
            "first_lesson_date": first_lesson_date,
            "rate": rate,
            "lesson_length": lesson_length,
            "out_of_teaching_range": out_of_teaching_range,
            "travel_fee_amount": travel_fee_amount,
            "lesson_interval": lesson_interval,
        }.items()
        if value is not None
    }
    overlap = clear_set & supplied.keys()
    if overlap:
        return {
            "status": "validation_error",
            "message": f"Fields cannot be updated and cleared together: {', '.join(sorted(overlap))}",
        }
    changes = {**supplied, **{field: None for field in clear_set}}
    if not changes:
        return {"status": "validation_error", "message": "No student changes were provided."}
    if "name" in changes:
        changes["name"] = _clean_text(changes["name"])
        if not changes["name"]:
            return {"status": "validation_error", "message": "name cannot be blank"}

    try:
        validated = StudentUpdate(**changes)
    except ValidationError as exc:
        return {
            "status": "validation_error",
            "message": "Invalid student update.",
            "details": exc.errors(include_url=False),
        }

    with get_connection() as conn:
        if _get_student_row(conn, student_id) is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }

        assignments = []
        values = []
        for field in changes:
            value = getattr(validated, field)
            if field == "first_lesson_date" and value is not None:
                value = value.isoformat()
            elif field == "out_of_teaching_range" and value is not None:
                value = 1 if value else 0
            assignments.append(f"{field} = ?")
            values.append(value)
        values.append(student_id)
        conn.execute(
            f"UPDATE students SET {', '.join(assignments)} WHERE id = ?",
            values,
        )
        conn.commit()
        row = _get_student_row(conn, student_id)
        profile = _student_profile(conn, row)
    return {
        "status": "success",
        "message": "Student updated.",
        "student": profile,
    }


def _lesson_to_dict(row, student_name: Optional[str] = None) -> dict[str, Any]:
    result = {
        "id": row["id"],
        "student_id": row["student_id"],
        "date": row["date"],
        "taught": row["taught"],
        "homework": row["homework"],
        "notes": row["notes"],
    }
    if student_name is not None:
        result["student_name"] = student_name
    return result


def _plan_to_dict(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "scheduled_date": row["scheduled_date"],
        "taught": row["taught"],
        "homework": row["homework"],
        "notes": row["notes"],
        "updated_at": row["updated_at"],
    }


def _scheduled_lessons_for_range(
    conn, start: date, end: date, student_id: Optional[str] = None
) -> list[dict[str, Any]]:
    if student_id:
        rows = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM students").fetchall()
    scheduled = []
    first_week_start = start - timedelta(days=start.weekday())
    last_week_start = end - timedelta(days=end.weekday())
    for row in rows:
        first_lesson_date = row["first_lesson_date"]
        if not first_lesson_date:
            continue
        anchors = get_schedule_anchors(conn, row["id"], first_lesson_date)
        week_start = first_week_start
        while week_start <= last_week_start:
            if is_lesson_week(
                week_start,
                first_lesson_date,
                _student_interval(row),
                anchors,
            ):
                lesson_date = lesson_date_for_week(week_start, first_lesson_date, anchors)
                if start <= lesson_date <= end:
                    scheduled.append(
                        {
                            "student_id": row["id"],
                            "student_name": row["name"],
                            "lesson_date": lesson_date.isoformat(),
                            "lesson_length": row["lesson_length"],
                            "rate": row["rate"],
                            "lesson_interval": _student_interval(row),
                        }
                    )
            week_start += timedelta(weeks=1)
    return sorted(
        scheduled,
        key=lambda item: (item["lesson_date"], _student_sort_key(item["student_name"])),
    )


def get_lessons_for_date_range(
    start_date: str,
    end_date: str,
    kind: str = "scheduled",
    student_id: Optional[str] = None,
) -> dict[str, Any]:
    if kind not in {"scheduled", "completed"}:
        return {
            "status": "validation_error",
            "message": 'kind must be "scheduled" or "completed"',
        }
    try:
        start = _parse_date(start_date, "start_date")
        end = _parse_date(end_date, "end_date")
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}
    if end < start:
        return {"status": "validation_error", "message": "end_date must not precede start_date"}
    if (end - start).days + 1 > MAX_DATE_RANGE_DAYS:
        return {
            "status": "validation_error",
            "message": f"Date range cannot exceed {MAX_DATE_RANGE_DAYS} days",
        }

    with get_connection() as conn:
        if student_id and _get_student_row(conn, student_id) is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        if kind == "scheduled":
            lessons = _scheduled_lessons_for_range(conn, start, end, student_id)
        else:
            sql = """SELECT lessons.*, students.name AS student_name
                     FROM lessons JOIN students ON students.id = lessons.student_id
                     WHERE lessons.date BETWEEN ? AND ?"""
            values: list[Any] = [start.isoformat(), end.isoformat()]
            if student_id:
                sql += " AND lessons.student_id = ?"
                values.append(student_id)
            sql += " ORDER BY lessons.date, students.name"
            rows = conn.execute(sql, values).fetchall()
            lessons = [_lesson_to_dict(row, row["student_name"]) for row in rows]
    return {
        "status": "success",
        "kind": kind,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "count": len(lessons),
        "lessons": lessons,
    }


def _record_completed_lesson_with_conn(
    conn,
    student,
    completed_on: date,
    taught: Optional[str],
    homework_assigned: Optional[str],
    notes: Optional[str],
    clear_lesson_plan: bool,
) -> dict[str, Any]:
    existing_lessons = conn.execute(
        "SELECT * FROM lessons WHERE student_id = ? AND date = ? ORDER BY id",
        (student["id"], completed_on.isoformat()),
    ).fetchall()
    matching = [
        row
        for row in existing_lessons
        if row["taught"] == taught
        and row["homework"] == homework_assigned
        and row["notes"] == notes
    ]
    conflicting = [row for row in existing_lessons if row not in matching]
    if conflicting:
        return {
            "status": "conflict",
            "message": (
                f'{student["name"]} already has a different lesson recorded on '
                f"{completed_on.isoformat()}. No changes were made."
            ),
            "student": _student_summary(student),
            "existing_lessons": [_lesson_to_dict(row) for row in existing_lessons],
        }

    already_recorded = bool(matching)
    if not matching:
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
                notes,
            ),
        )
        lesson = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    else:
        lesson = matching[0]
    if clear_lesson_plan:
        conn.execute("DELETE FROM lesson_plans WHERE student_id = ?", (student["id"],))
    return {
        "status": "success",
        "already_recorded": already_recorded,
        "message": (
            "The matching completed lesson already existed."
            if already_recorded
            else "The completed lesson was recorded."
        ),
        "student": _student_summary(student),
        "lesson": _lesson_to_dict(lesson),
        "lesson_plan_cleared": clear_lesson_plan,
    }


def record_completed_lesson(
    student_id: str,
    lesson_date: Optional[str] = None,
    taught: Optional[str] = None,
    homework_assigned: Optional[str] = None,
    notes: Optional[str] = None,
    clear_lesson_plan: bool = False,
) -> dict[str, Any]:
    try:
        completed_on = _parse_date(lesson_date, "lesson_date", default=studio_today())
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}
    taught = _clean_text(taught)
    homework_assigned = _clean_text(homework_assigned)
    notes = _clean_text(notes)
    if not any((taught, homework_assigned, notes)):
        return {
            "status": "validation_error",
            "message": "Provide at least one completed-lesson detail: taught, homework_assigned, or notes.",
        }

    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        result = _record_completed_lesson_with_conn(
            conn,
            student,
            completed_on,
            taught,
            homework_assigned,
            notes,
            clear_lesson_plan,
        )
        if result["status"] != "conflict":
            conn.commit()
        return result


def get_lesson_plan(student_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        row = conn.execute(
            "SELECT * FROM lesson_plans WHERE student_id = ?", (student_id,)
        ).fetchone()
    return {
        "status": "success",
        "student": _student_summary(student),
        "plan": _plan_to_dict(row) if row else None,
    }


def _upsert_lesson_plan_with_conn(conn, student, changes: dict[str, Any]) -> dict[str, Any]:
    existing = conn.execute(
        "SELECT * FROM lesson_plans WHERE student_id = ?", (student["id"],)
    ).fetchone()
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if existing:
        values = {
            field: changes.get(field, existing[field])
            for field in ("scheduled_date", "taught", "homework", "notes")
        }
        conn.execute(
            """UPDATE lesson_plans
               SET scheduled_date = ?, taught = ?, homework = ?, notes = ?, updated_at = ?
               WHERE student_id = ?""",
            (
                values["scheduled_date"],
                values["taught"],
                values["homework"],
                values["notes"],
                now,
                student["id"],
            ),
        )
        action = "updated"
    else:
        plan_id = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO lesson_plans (
                   id, student_id, scheduled_date, taught, homework, notes, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                plan_id,
                student["id"],
                changes.get("scheduled_date"),
                changes.get("taught"),
                changes.get("homework"),
                changes.get("notes"),
                now,
            ),
        )
        action = "created"
    row = conn.execute(
        "SELECT * FROM lesson_plans WHERE student_id = ?", (student["id"],)
    ).fetchone()
    return {
        "status": "success",
        "message": f"Lesson plan {action}.",
        "student": _student_summary(student),
        "plan": _plan_to_dict(row),
    }


def update_lesson_plan(
    student_id: str,
    scheduled_date: Optional[str] = None,
    taught: Optional[str] = None,
    homework: Optional[str] = None,
    notes: Optional[str] = None,
    clear_fields: Optional[list[str]] = None,
) -> dict[str, Any]:
    clear_set = set(clear_fields or [])
    invalid_clear = clear_set - LESSON_PLAN_CLEARABLE_FIELDS
    if invalid_clear:
        return {
            "status": "validation_error",
            "message": f"Fields cannot be cleared: {', '.join(sorted(invalid_clear))}",
        }
    supplied = {
        key: value
        for key, value in {
            "scheduled_date": scheduled_date,
            "taught": taught,
            "homework": homework,
            "notes": notes,
        }.items()
        if value is not None
    }
    overlap = clear_set & supplied.keys()
    if overlap:
        return {
            "status": "validation_error",
            "message": f"Fields cannot be updated and cleared together: {', '.join(sorted(overlap))}",
        }
    changes = {**supplied, **{field: None for field in clear_set}}
    if not changes:
        return {"status": "validation_error", "message": "No lesson-plan changes were provided."}
    if "scheduled_date" in changes and changes["scheduled_date"] is not None:
        try:
            changes["scheduled_date"] = _parse_date(
                changes["scheduled_date"], "scheduled_date"
            ).isoformat()
        except ValueError as exc:
            return {"status": "validation_error", "message": str(exc)}
    for field in ("taught", "homework", "notes"):
        if field in changes and changes[field] is not None:
            changes[field] = _clean_text(changes[field])

    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        existing = conn.execute(
            "SELECT id FROM lesson_plans WHERE student_id = ?", (student_id,)
        ).fetchone()
        if existing is None and all(value is None for value in changes.values()):
            return {
                "status": "validation_error",
                "message": "Cannot create a lesson plan containing only cleared fields.",
            }
        result = _upsert_lesson_plan_with_conn(conn, student, changes)
        conn.commit()
        return result


def _week_context(reference_date: Optional[str]) -> tuple[date, date, date]:
    reference = _parse_date(reference_date, "reference_date", default=studio_today())
    week_start = reference - timedelta(days=reference.weekday())
    return reference, week_start, week_start + timedelta(days=6)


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


def _payment_entry(
    student: dict[str, Any], payment, reference: date, year: int, month: str, week_meta: dict
) -> dict[str, Any]:
    paid = bool(payment["paid"]) if payment else False
    lesson_date_value = student["lesson_date"]
    lesson_date_parsed = (
        date.fromisoformat(lesson_date_value) if lesson_date_value is not None else None
    )
    return {
        **student,
        "year": year,
        "month": month,
        "week": week_meta["week"],
        "week_start": week_meta["week_start"],
        "payment_id": payment["id"] if payment else None,
        "payment_record_exists": payment is not None,
        "paid": paid,
        "paid_date": payment["paid_date"] if payment else None,
        "amount": (
            payment["amount"]
            if payment is not None and payment["amount"] is not None
            else student["rate"]
        ),
        "notes": payment["notes"] if payment else None,
        "due": bool(lesson_date_parsed and lesson_date_parsed <= reference),
        "upcoming": bool(lesson_date_parsed and lesson_date_parsed > reference),
    }


def get_payment_status(
    reference_date: Optional[str] = None,
    student_id: Optional[str] = None,
    status_filter: str = "all",
) -> dict[str, Any]:
    if status_filter not in {"all", "paid", "unpaid"}:
        return {
            "status": "validation_error",
            "message": 'status_filter must be "all", "paid", or "unpaid"',
        }
    try:
        reference, week_start, week_end = _week_context(reference_date)
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}
    week_info = week_def_for_date(reference)
    if week_info is None:
        return {"status": "validation_error", "message": "Could not determine the billing week."}
    year, month, week_meta = week_info

    with get_connection() as conn:
        if student_id and _get_student_row(conn, student_id) is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        scheduled = _scheduled_lessons_for_range(conn, week_start, week_end, student_id)
        entries = [
            _payment_entry(
                student,
                _payment_for_week(conn, student["student_id"], year, month, week_meta),
                reference,
                year,
                month,
                week_meta,
            )
            for student in scheduled
        ]
    if status_filter == "paid":
        entries = [entry for entry in entries if entry["paid"]]
    elif status_filter == "unpaid":
        entries = [entry for entry in entries if not entry["paid"]]
    return {
        "status": "success",
        "reference_date": reference.isoformat(),
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "status_filter": status_filter,
        "count": len(entries),
        "payments": entries,
    }


def mark_payment(
    student_id: str,
    reference_date: Optional[str] = None,
    paid: bool = True,
    paid_date: Optional[str] = None,
    amount: Optional[float] = None,
    notes: Optional[str] = None,
    clear_notes: bool = False,
) -> dict[str, Any]:
    try:
        reference, week_start, week_end = _week_context(reference_date)
        paid_on = (
            _parse_date(paid_date, "paid_date", default=studio_today()) if paid else None
        )
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}
    if amount is not None and (isinstance(amount, bool) or amount < 0):
        return {"status": "validation_error", "message": "amount must be zero or greater"}
    if clear_notes and notes is not None:
        return {
            "status": "validation_error",
            "message": "notes and clear_notes cannot be used together",
        }
    week_info = week_def_for_date(reference)
    if week_info is None:
        return {"status": "validation_error", "message": "Could not determine the billing week."}
    year, month, week_meta = week_info

    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        scheduled = _scheduled_lessons_for_range(conn, week_start, week_end, student_id)
        existing = _payment_for_week(conn, student_id, year, month, week_meta)
        if not scheduled and existing is None:
            return {
                "status": "validation_error",
                "message": "No lesson is scheduled for this student in the selected week.",
            }

        amount_value = (
            amount
            if amount is not None
            else existing["amount"]
            if existing is not None and existing["amount"] is not None
            else student["rate"]
        )
        notes_value = (
            None
            if clear_notes
            else _clean_text(notes)
            if notes is not None
            else existing["notes"]
            if existing is not None
            else None
        )
        if existing:
            payment_id = existing["id"]
            conn.execute(
                """UPDATE payments
                   SET paid = ?, paid_date = ?, amount = ?, notes = ?,
                       year = ?, month = ?, week = ?, week_start = ?
                   WHERE id = ?""",
                (
                    1 if paid else 0,
                    paid_on.isoformat() if paid_on else None,
                    amount_value,
                    notes_value,
                    year,
                    month,
                    week_meta["week"],
                    week_meta["week_start"],
                    payment_id,
                ),
            )
        else:
            payment_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO payments (
                       id, student_id, year, month, week, week_start,
                       paid, paid_date, amount, notes
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    payment_id,
                    student_id,
                    year,
                    month,
                    week_meta["week"],
                    week_meta["week_start"],
                    1 if paid else 0,
                    paid_on.isoformat() if paid_on else None,
                    amount_value,
                    notes_value,
                ),
            )
        conn.commit()
        payment = conn.execute(
            "SELECT * FROM payments WHERE id = ?", (payment_id,)
        ).fetchone()
        scheduled_entry = scheduled[0] if scheduled else {
            "student_id": student["id"],
            "student_name": student["name"],
            "lesson_date": None,
            "lesson_length": student["lesson_length"],
            "rate": student["rate"],
            "lesson_interval": _student_interval(student),
        }
        entry = _payment_entry(
            scheduled_entry, payment, reference, year, month, week_meta
        )
    return {
        "status": "success",
        "message": "Payment marked paid." if paid else "Payment marked unpaid.",
        "payment": entry,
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
        lesson_result = _record_completed_lesson_with_conn(
            conn,
            student,
            completed_on,
            taught,
            homework_assigned,
            lesson_notes,
            False,
        )
        if lesson_result["status"] == "conflict":
            return lesson_result
        plan_result = _upsert_lesson_plan_with_conn(
            conn,
            student,
            {
                "scheduled_date": scheduled_for.isoformat(),
                "taught": planned_teaching,
                "homework": planned_homework,
                "notes": plan_notes,
            },
        )
        conn.commit()
    return {
        "status": (
            "already_recorded" if lesson_result["already_recorded"] else "success"
        ),
        "message": (
            "The matching completed lesson already existed; the next plan was updated."
            if lesson_result["already_recorded"]
            else "The completed lesson was recorded and the next lesson plan was saved."
        ),
        "student": _student_summary(student),
        "name_match": resolution["matched_by"],
        "completed_lesson": lesson_result["lesson"],
        "next_lesson_plan": plan_result["plan"],
    }


def list_lessons_this_week(reference_date: Optional[str] = None) -> dict[str, Any]:
    try:
        reference, week_start, week_end = _week_context(reference_date)
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}
    result = get_lessons_for_date_range(
        week_start.isoformat(), week_end.isoformat(), kind="scheduled"
    )
    if result["status"] != "success":
        return result
    students = [
        {
            "id": lesson["student_id"],
            "name": lesson["student_name"],
            "lesson_date": lesson["lesson_date"],
            "lesson_length": lesson["lesson_length"],
            "rate": lesson["rate"],
            "lesson_interval": lesson["lesson_interval"],
        }
        for lesson in result["lessons"]
    ]
    return {
        "status": "success",
        "reference_date": reference.isoformat(),
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "count": len(students),
        "students": students,
    }


def list_unpaid_students_this_week(reference_date: Optional[str] = None) -> dict[str, Any]:
    result = get_payment_status(reference_date, status_filter="unpaid")
    if result["status"] != "success":
        return result
    students = [
        {
            "id": payment["student_id"],
            "name": payment["student_name"],
            "lesson_date": payment["lesson_date"],
            "lesson_length": payment["lesson_length"],
            "rate": payment["rate"],
            "lesson_interval": payment["lesson_interval"],
            "amount": payment["amount"],
            "payment_record_exists": payment["payment_record_exists"],
            "overdue_as_of_reference_date": payment["due"],
        }
        for payment in result["payments"]
    ]
    return {
        "status": "success",
        "reference_date": result["reference_date"],
        "week_start": result["week_start"],
        "week_end": result["week_end"],
        "definition": "Scheduled this Monday-Sunday week and not marked paid for that week.",
        "count": len(students),
        "students": students,
    }
