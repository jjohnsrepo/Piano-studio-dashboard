"""Application services exposed to trusted local agent integrations."""

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from pydantic import ValidationError

from database import (
    explicit_lesson_dates_for_week,
    get_connection,
    get_scheduled_lesson_date,
    has_overdue_payments,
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
MATERIAL_CLEARABLE_FIELDS = {"composer_author", "started_date", "ended_date", "notes"}
MATERIAL_TYPES = {"piece", "method_book"}
MATERIAL_STATUSES = {"in_progress", "completed", "dropped"}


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


def _parse_optional_date(value: Optional[str], field_name: str) -> Optional[date]:
    return _parse_date(value, field_name) if value is not None else None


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
    scheduled = get_scheduled_lesson_date(conn, row["id"])
    return scheduled.isoformat() if scheduled else None


def _compute_has_overdue_payments(conn, row) -> bool:
    return has_overdue_payments(conn, row["id"])


def _student_profile(conn, row) -> dict[str, Any]:
    next_lesson_date = _compute_next_lesson_date(conn, row)
    return {
        "id": row["id"],
        "name": row["name"],
        "age": row["age"],
        "parent_name": row["parent_name"],
        "first_lesson_date": row["first_lesson_date"],
        "next_lesson_date": next_lesson_date,
        "next_lesson_overdue": bool(
            next_lesson_date
            and date.fromisoformat(next_lesson_date) < studio_today()
        ),
        "rate": row["rate"],
        "lesson_length": row["lesson_length"],
        "out_of_teaching_range": bool(row["out_of_teaching_range"]),
        "has_overdue_payments": _compute_has_overdue_payments(conn, row),
        "travel_fee_amount": row["travel_fee_amount"],
        "lesson_interval": _student_interval(row),
        "is_archived": row["archived_at"] is not None,
        "archived_at": row["archived_at"],
    }


def _student_search_result(conn, row) -> dict[str, Any]:
    next_lesson_date = _compute_next_lesson_date(conn, row)
    return {
        "id": row["id"],
        "name": row["name"],
        "parent_name": row["parent_name"],
        "next_lesson_date": next_lesson_date,
        "next_lesson_overdue": bool(
            next_lesson_date
            and date.fromisoformat(next_lesson_date) < studio_today()
        ),
        "rate": row["rate"],
        "lesson_length": row["lesson_length"],
        "lesson_interval": _student_interval(row),
        "is_archived": row["archived_at"] is not None,
        "archived_at": row["archived_at"],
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

    rows = conn.execute(
        "SELECT * FROM students WHERE archived_at IS NULL ORDER BY name"
    ).fetchall()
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


def search_students(
    query: Optional[str] = None,
    limit: int = 25,
    status_filter: str = "active",
) -> dict[str, Any]:
    if not 1 <= limit <= 100:
        return {
            "status": "validation_error",
            "message": "limit must be between 1 and 100",
        }
    if status_filter not in {"active", "archived", "all"}:
        return {
            "status": "validation_error",
            "message": 'status_filter must be "active", "archived", or "all"',
        }
    normalized = _normalized_name(query or "")
    with get_connection() as conn:
        clauses = []
        if status_filter == "active":
            clauses.append("archived_at IS NULL")
        elif status_filter == "archived":
            clauses.append("archived_at IS NOT NULL")
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(f"SELECT * FROM students{where}").fetchall()
        if normalized:
            rows = [
                row
                for row in rows
                if normalized in _normalized_name(row["name"])
                or normalized in _normalized_name(row["parent_name"] or "")
            ]
        rows = sorted(rows, key=lambda row: _student_sort_key(row["name"]))[:limit]
        results = [_student_search_result(conn, row) for row in rows]
    return {
        "status": "success",
        "query": query,
        "status_filter": status_filter,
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


def _archived_conflict(row) -> Optional[dict[str, Any]]:
    if row["archived_at"] is None:
        return None
    return {
        "status": "conflict",
        "message": "Student is archived; restore the student before making changes.",
    }


def _status_event_to_dict(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "event_type": row["event_type"],
        "occurred_at": row["occurred_at"],
        "source": row["source"],
        "reason": row["reason"],
    }


def get_student_status_history(student_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        rows = conn.execute(
            """SELECT * FROM student_status_events
               WHERE student_id = ?
               ORDER BY occurred_at DESC, id DESC""",
            (student_id,),
        ).fetchall()
    events = [_status_event_to_dict(row) for row in rows]
    return {
        "status": "success",
        "student_id": student_id,
        "count": len(events),
        "events": events,
    }


def _change_student_archive_state(
    student_id: str,
    *,
    archive: bool,
    reason: Optional[str],
) -> dict[str, Any]:
    cleaned_reason = _clean_text(reason)
    if cleaned_reason and len(cleaned_reason) > 500:
        return {
            "status": "validation_error",
            "message": "reason cannot exceed 500 characters.",
        }
    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        is_archived = student["archived_at"] is not None
        if archive and is_archived:
            return {"status": "conflict", "message": "Student is already archived."}
        if not archive and not is_archived:
            return {"status": "conflict", "message": "Student is already active."}

        occurred_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        event_type = "archived" if archive else "restored"
        conn.execute(
            "UPDATE students SET archived_at = ? WHERE id = ?",
            (occurred_at if archive else None, student_id),
        )
        event_id = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO student_status_events (
                   id, student_id, event_type, occurred_at, source, reason
               ) VALUES (?, ?, ?, ?, 'mcp', ?)""",
            (event_id, student_id, event_type, occurred_at, cleaned_reason),
        )
        conn.commit()
        updated = _get_student_row(conn, student_id)
        event = conn.execute(
            "SELECT * FROM student_status_events WHERE id = ?", (event_id,)
        ).fetchone()
        profile = _student_profile(conn, updated)
    return {
        "status": "success",
        "message": f"Student {event_type}.",
        "student": profile,
        "event": _status_event_to_dict(event),
    }


def archive_student(student_id: str, reason: Optional[str] = None) -> dict[str, Any]:
    return _change_student_archive_state(
        student_id,
        archive=True,
        reason=reason,
    )


def restore_student(student_id: str, reason: Optional[str] = None) -> dict[str, Any]:
    return _change_student_archive_state(
        student_id,
        archive=False,
        reason=reason,
    )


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
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        archived = _archived_conflict(student)
        if archived:
            return archived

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


def _material_to_dict(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "title": row["title"],
        "item_type": row["item_type"],
        "composer_author": row["composer_author"],
        "started_date": row["started_date"],
        "status": row["status"],
        "ended_date": row["ended_date"],
        "notes": row["notes"],
    }


def _validate_material_state(
    *, status: str, started_date: Optional[str], ended_date: Optional[str]
) -> Optional[str]:
    if status == "in_progress" and ended_date is not None:
        return "In-progress material cannot have an ended date."
    if started_date is not None and ended_date is not None:
        if date.fromisoformat(ended_date) < date.fromisoformat(started_date):
            return "ended_date cannot be earlier than started_date."
    return None


def list_student_materials(
    student_id: str,
    status_filter: str = "all",
    item_type: Optional[str] = None,
) -> dict[str, Any]:
    if status_filter not in {"all", *MATERIAL_STATUSES}:
        return {
            "status": "validation_error",
            "message": 'status_filter must be "all", "in_progress", "completed", or "dropped".',
        }
    if item_type is not None and item_type not in MATERIAL_TYPES:
        return {
            "status": "validation_error",
            "message": 'item_type must be "piece" or "method_book".',
        }

    with get_connection() as conn:
        if _get_student_row(conn, student_id) is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        clauses = ["student_id = ?"]
        values: list[Any] = [student_id]
        if status_filter != "all":
            clauses.append("status = ?")
            values.append(status_filter)
        if item_type is not None:
            clauses.append("item_type = ?")
            values.append(item_type)
        rows = conn.execute(
            f"""SELECT * FROM student_materials
                WHERE {' AND '.join(clauses)}
                ORDER BY
                    CASE status WHEN 'in_progress' THEN 0 ELSE 1 END,
                    CASE WHEN status = 'in_progress' THEN started_date END DESC,
                    CASE WHEN status != 'in_progress' THEN ended_date END DESC,
                    started_date DESC,
                    title COLLATE NOCASE""",
            values,
        ).fetchall()
    materials = [_material_to_dict(row) for row in rows]
    return {
        "status": "success",
        "student_id": student_id,
        "count": len(materials),
        "materials": materials,
    }


def add_student_material(
    student_id: str,
    title: str,
    item_type: str,
    composer_author: Optional[str] = None,
    started_date: Optional[str] = None,
    status: str = "in_progress",
    ended_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    cleaned_title = _clean_text(title)
    if not cleaned_title:
        return {"status": "validation_error", "message": "title cannot be blank."}
    if item_type not in MATERIAL_TYPES:
        return {
            "status": "validation_error",
            "message": 'item_type must be "piece" or "method_book".',
        }
    if status not in MATERIAL_STATUSES:
        return {
            "status": "validation_error",
            "message": 'status must be "in_progress", "completed", or "dropped".',
        }
    try:
        parsed_start = _parse_optional_date(started_date, "started_date")
        parsed_end = _parse_optional_date(ended_date, "ended_date")
    except ValueError as exc:
        return {"status": "validation_error", "message": str(exc)}
    normalized_start = parsed_start.isoformat() if parsed_start else None
    normalized_end = parsed_end.isoformat() if parsed_end else None
    date_error = _validate_material_state(
        status=status,
        started_date=normalized_start,
        ended_date=normalized_end,
    )
    if date_error:
        return {"status": "validation_error", "message": date_error}

    material_id = str(uuid.uuid4())
    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        archived = _archived_conflict(student)
        if archived:
            return archived
        conn.execute(
            """INSERT INTO student_materials (
                   id, student_id, title, item_type, composer_author,
                   started_date, status, ended_date, notes
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                material_id,
                student_id,
                cleaned_title,
                item_type,
                _clean_text(composer_author),
                normalized_start,
                status,
                normalized_end,
                _clean_text(notes),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM student_materials WHERE id = ?", (material_id,)
        ).fetchone()
    return {
        "status": "success",
        "message": "Student material added.",
        "material": _material_to_dict(row),
    }


def update_student_material(
    student_id: str,
    material_id: str,
    title: Optional[str] = None,
    item_type: Optional[str] = None,
    composer_author: Optional[str] = None,
    started_date: Optional[str] = None,
    status: Optional[str] = None,
    ended_date: Optional[str] = None,
    notes: Optional[str] = None,
    clear_fields: Optional[list[str]] = None,
) -> dict[str, Any]:
    clear_set = set(clear_fields or [])
    invalid_clear = clear_set - MATERIAL_CLEARABLE_FIELDS
    if invalid_clear:
        return {
            "status": "validation_error",
            "message": f"Fields cannot be cleared: {', '.join(sorted(invalid_clear))}",
        }
    supplied = {
        key: value
        for key, value in {
            "title": title,
            "item_type": item_type,
            "composer_author": composer_author,
            "started_date": started_date,
            "status": status,
            "ended_date": ended_date,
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
        return {"status": "validation_error", "message": "No material changes were provided."}

    if "title" in changes:
        changes["title"] = _clean_text(changes["title"])
        if not changes["title"]:
            return {"status": "validation_error", "message": "title cannot be blank."}
    if "item_type" in changes and changes["item_type"] not in MATERIAL_TYPES:
        return {
            "status": "validation_error",
            "message": 'item_type must be "piece" or "method_book".',
        }
    if "status" in changes and changes["status"] not in MATERIAL_STATUSES:
        return {
            "status": "validation_error",
            "message": 'status must be "in_progress", "completed", or "dropped".',
        }
    for field in ("composer_author", "notes"):
        if field in changes and changes[field] is not None:
            changes[field] = _clean_text(changes[field])
    for field in ("started_date", "ended_date"):
        if field in changes and changes[field] is not None:
            try:
                changes[field] = _parse_date(changes[field], field).isoformat()
            except ValueError as exc:
                return {"status": "validation_error", "message": str(exc)}

    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        archived = _archived_conflict(student)
        if archived:
            return archived
        existing = conn.execute(
            "SELECT * FROM student_materials WHERE id = ? AND student_id = ?",
            (material_id, student_id),
        ).fetchone()
        if existing is None:
            return {
                "status": "not_found",
                "message": f'Material "{material_id}" was not found for that student.',
            }
        merged = {
            "status": changes.get("status", existing["status"]),
            "started_date": changes.get("started_date", existing["started_date"]),
            "ended_date": changes.get("ended_date", existing["ended_date"]),
        }
        date_error = _validate_material_state(**merged)
        if date_error:
            return {"status": "validation_error", "message": date_error}

        assignments = [f"{field} = ?" for field in changes]
        values = [*changes.values(), material_id]
        conn.execute(
            f"UPDATE student_materials SET {', '.join(assignments)} WHERE id = ?",
            values,
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM student_materials WHERE id = ?", (material_id,)
        ).fetchone()
    return {
        "status": "success",
        "message": "Student material updated.",
        "material": _material_to_dict(row),
    }


def _scheduled_lessons_for_range(
    conn, start: date, end: date, student_id: Optional[str] = None
) -> list[dict[str, Any]]:
    sql = """SELECT students.*, lesson_plans.scheduled_date
             FROM lesson_plans
             JOIN students ON students.id = lesson_plans.student_id
             WHERE lesson_plans.scheduled_date BETWEEN ? AND ?
               AND students.archived_at IS NULL"""
    values: list[Any] = [start.isoformat(), end.isoformat()]
    if student_id:
        sql += " AND students.id = ?"
        values.append(student_id)
    rows = conn.execute(sql, values).fetchall()
    scheduled = [
        {
            "student_id": row["id"],
            "student_name": row["name"],
            "lesson_date": row["scheduled_date"],
            "lesson_length": row["lesson_length"],
            "rate": row["rate"],
            "lesson_interval": _student_interval(row),
        }
        for row in rows
    ]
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
    plan = conn.execute(
        "SELECT * FROM lesson_plans WHERE student_id = ?",
        (student["id"],),
    ).fetchone()
    consumes_matching_plan = bool(
        plan
        and plan["scheduled_date"]
        and plan["scheduled_date"] == completed_on.isoformat()
    )
    if consumes_matching_plan:
        taught = taught if taught is not None else plan["taught"]
        homework_assigned = (
            homework_assigned if homework_assigned is not None else plan["homework"]
        )
        notes = notes if notes is not None else plan["notes"]
    if not any((taught, homework_assigned, notes)) and not existing_lessons:
        return {
            "status": "validation_error",
            "message": "Provide at least one completed-lesson detail: taught, homework_assigned, or notes.",
        }

    matching = [
        row
        for row in existing_lessons
        if (taught is None or row["taught"] == taught)
        and (homework_assigned is None or row["homework"] == homework_assigned)
        and (notes is None or row["notes"] == notes)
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
    lesson_plan_cleared = consumes_matching_plan or clear_lesson_plan
    if lesson_plan_cleared:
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
        "lesson_plan_cleared": lesson_plan_cleared,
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
    with get_connection() as conn:
        student = _get_student_row(conn, student_id)
        if student is None:
            return {
                "status": "not_found",
                "message": f'Student "{student_id}" was not found.',
            }
        archived = _archived_conflict(student)
        if archived:
            return archived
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
        archived = _archived_conflict(student)
        if archived:
            return archived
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
    student,
    payment,
    lesson_dates: list[date],
    reference: date,
    week_end: date,
    year: int,
    month: str,
    week_meta: dict,
) -> dict[str, Any]:
    paid = bool(payment["paid"]) if payment else False
    due = (
        min(lesson_dates) <= reference
        if lesson_dates
        else paid or week_end < reference
    )
    return {
        "student_id": student["id"],
        "student_name": student["name"],
        "lesson_date": lesson_dates[0].isoformat() if lesson_dates else None,
        "lesson_dates": [value.isoformat() for value in lesson_dates],
        "lesson_length": student["lesson_length"],
        "rate": student["rate"],
        "lesson_interval": _student_interval(student),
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
        "due": due,
        "upcoming": not due,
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
        if student_id:
            students = [_get_student_row(conn, student_id)]
        else:
            students = conn.execute(
                "SELECT * FROM students WHERE archived_at IS NULL"
            ).fetchall()
        entries = []
        for student in students:
            payment = _payment_for_week(
                conn, student["id"], year, month, week_meta
            )
            lesson_dates = explicit_lesson_dates_for_week(
                conn, student["id"], week_start
            )
            if not lesson_dates and payment is None:
                continue
            entries.append(
                _payment_entry(
                    student,
                    payment,
                    lesson_dates,
                    reference,
                    week_end,
                    year,
                    month,
                    week_meta,
                )
            )
        entries.sort(key=lambda item: _student_sort_key(item["student_name"]))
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
        archived = _archived_conflict(student)
        if archived:
            return archived
        lesson_dates = explicit_lesson_dates_for_week(conn, student_id, week_start)
        existing = _payment_for_week(conn, student_id, year, month, week_meta)
        if not lesson_dates and existing is None:
            return {
                "status": "validation_error",
                "message": "No explicit lesson or payment exists for this student in the selected week.",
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
        entry = _payment_entry(
            student,
            payment,
            lesson_dates,
            reference,
            week_end,
            year,
            month,
            week_meta,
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
        "definition": "Explicit lesson or payment record in this Monday-Sunday week and not marked paid.",
        "count": len(students),
        "students": students,
    }
