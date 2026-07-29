"""Local stdio MCP server for the Piano Studio Dashboard."""

import argparse
import os
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from database import init_db
from studio_service import (
    add_student_material as add_student_material_service,
    archive_student as archive_student_service,
    get_lesson_plan as get_lesson_plan_service,
    get_lessons_for_date_range as get_lessons_for_date_range_service,
    get_payment_status as get_payment_status_service,
    get_student as get_student_service,
    get_student_status_history as get_student_status_history_service,
    list_lessons_this_week as list_lessons_this_week_service,
    list_student_materials as list_student_materials_service,
    list_unpaid_students_this_week as list_unpaid_students_this_week_service,
    mark_payment as mark_payment_service,
    record_completed_lesson as record_completed_lesson_service,
    record_lesson_and_plan_next as record_lesson_and_plan_next_service,
    restore_student as restore_student_service,
    search_students as search_students_service,
    update_lesson_plan as update_lesson_plan_service,
    update_student_material as update_student_material_service,
    update_student as update_student_service,
)

mcp = FastMCP(
    "Piano Studio Dashboard",
    stateless_http=True,
    json_response=True,
    instructions=(
        "Tools for a piano teacher. Use search_students to obtain a student ID before "
        "calling composable read or write tools. lesson_plans.scheduled_date is the only "
        "source of truth for a future lesson; typical frequency is informational, so never "
        "infer or manufacture a date. For repertoire, completed means passed off, while "
        "dropped means work stopped without completion. Add a new material record when a "
        "student revisits something, and never infer missing historical dates or repertoire "
        "changes from lesson text. Use record_lesson_and_plan_next only after the teacher "
        "says a lesson has finished and also provides the next plan. Dates must be ISO "
        "YYYY-MM-DD. Student searches return active students by default. Archived students "
        "are read-only and excluded from schedules and payment calculations until restored. "
        "Use the lifecycle tools for archive/restore actions; permanent deletion is never "
        "available through MCP. Never guess an ID or retry a write after not_found, conflict, "
        "ambiguous, or validation_error; explain the issue and ask for clarification."
    ),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Piano Studio MCP server.")
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default=os.getenv("PIANO_MCP_TRANSPORT", "stdio"),
        help="MCP transport (default: stdio).",
    )
    parser.add_argument(
        "--host",
        default=os.getenv("PIANO_MCP_HOST", "127.0.0.1"),
        help="HTTP bind address (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("PIANO_MCP_PORT", "8002")),
        help="HTTP port (default: 8002).",
    )
    parser.add_argument(
        "--allowed-host",
        action="append",
        default=[
            value.strip()
            for value in os.getenv("PIANO_MCP_ALLOWED_HOSTS", "").split(",")
            if value.strip()
        ],
        help=(
            "Additional allowed HTTP Host header, including port. Repeat for multiple "
            "hosts (example: --allowed-host 192.168.1.50:8002)."
        ),
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    return args


@mcp.tool()
def record_lesson_and_plan_next(
    student_name: str,
    next_lesson_date: str,
    taught: str | None = None,
    homework_assigned: str | None = None,
    planned_teaching: str | None = None,
    lesson_date: str | None = None,
    lesson_notes: str | None = None,
    planned_homework: str | None = None,
    plan_notes: str | None = None,
) -> dict:
    """Record a completed lesson and replace that student's next lesson plan atomically.

    Use ISO YYYY-MM-DD dates. lesson_date defaults to today in STUDIO_TIMEZONE.
    homework_assigned belongs to the completed lesson. planned_teaching and
    planned_homework belong to the upcoming lesson. The tool accepts an exact full
    name or a unique first name and refuses ambiguous matches.
    """
    return record_lesson_and_plan_next_service(
        student_name=student_name,
        next_lesson_date=next_lesson_date,
        taught=taught,
        homework_assigned=homework_assigned,
        planned_teaching=planned_teaching,
        lesson_date=lesson_date,
        lesson_notes=lesson_notes,
        planned_homework=planned_homework,
        plan_notes=plan_notes,
    )


@mcp.tool()
def search_students(
    query: str | None = None,
    limit: int = 25,
    status_filter: Literal["active", "archived", "all"] = "active",
) -> dict:
    """Search students by student or parent name and return stable student IDs.

    An empty query lists students. Active students are returned by default; set
    status_filter to archived or all only when lifecycle/history work requires it.
    Use the returned ID for subsequent tools. limit must be between 1 and 100.
    """
    return search_students_service(
        query=query,
        limit=limit,
        status_filter=status_filter,
    )


@mcp.tool()
def get_student(student_id: str) -> dict:
    """Get a complete student profile by the ID returned from search_students."""
    return get_student_service(student_id)


@mcp.tool()
def archive_student(student_id: str, reason: str | None = None) -> dict:
    """Archive an active student while preserving every studio record.

    Archived students become read-only and leave active schedules and payment
    calculations. reason is optional and is retained in the lifecycle history.
    """
    return archive_student_service(student_id=student_id, reason=reason)


@mcp.tool()
def restore_student(student_id: str, reason: str | None = None) -> dict:
    """Restore an archived student to the active teaching pool.

    Any preserved lesson plan becomes active again. reason is optional and is
    retained in the lifecycle history.
    """
    return restore_student_service(student_id=student_id, reason=reason)


@mcp.tool()
def get_student_status_history(student_id: str) -> dict:
    """List immutable archive and restore events for one student."""
    return get_student_status_history_service(student_id=student_id)


@mcp.tool()
def update_student(
    student_id: str,
    name: str | None = None,
    age: int | None = None,
    parent_name: str | None = None,
    first_lesson_date: str | None = None,
    rate: float | None = None,
    lesson_length: int | None = None,
    out_of_teaching_range: bool | None = None,
    travel_fee_amount: float | None = None,
    lesson_interval: Literal["weekly", "biweekly"] | None = None,
    clear_fields: list[
        Literal[
            "age",
            "parent_name",
            "first_lesson_date",
            "rate",
            "lesson_length",
            "travel_fee_amount",
        ]
    ]
    | None = None,
) -> dict:
    """Partially update a student by ID.

    Omitted values are preserved. Use clear_fields to intentionally clear nullable
    values. first_lesson_date must be ISO YYYY-MM-DD. lesson_interval records a
    typical frequency only and never generates dates.
    """
    return update_student_service(
        student_id=student_id,
        name=name,
        age=age,
        parent_name=parent_name,
        first_lesson_date=first_lesson_date,
        rate=rate,
        lesson_length=lesson_length,
        out_of_teaching_range=out_of_teaching_range,
        travel_fee_amount=travel_fee_amount,
        lesson_interval=lesson_interval,
        clear_fields=clear_fields,
    )


@mcp.tool()
def get_lessons_for_date_range(
    start_date: str,
    end_date: str,
    kind: Literal["scheduled", "completed"] = "scheduled",
    student_id: str | None = None,
) -> dict:
    """Get explicit active-plan dates or completed lesson history in an inclusive range.

    Dates must be ISO YYYY-MM-DD and the range cannot exceed 366 days. Optionally
    restrict the results to one student ID.
    """
    return get_lessons_for_date_range_service(
        start_date=start_date,
        end_date=end_date,
        kind=kind,
        student_id=student_id,
    )


@mcp.tool()
def record_completed_lesson(
    student_id: str,
    lesson_date: str | None = None,
    taught: str | None = None,
    homework_assigned: str | None = None,
    notes: str | None = None,
    clear_lesson_plan: bool = False,
) -> dict:
    """Record a completed lesson and consume a plan scheduled for the same date.

    lesson_date defaults to today. A plan scheduled for the completed date is consumed
    automatically; set clear_lesson_plan only to force-clear a plan on another date.
    Identical retries do not create duplicates.
    """
    return record_completed_lesson_service(
        student_id=student_id,
        lesson_date=lesson_date,
        taught=taught,
        homework_assigned=homework_assigned,
        notes=notes,
        clear_lesson_plan=clear_lesson_plan,
    )


@mcp.tool()
def get_lesson_plan(student_id: str) -> dict:
    """Get a student's active lesson plan by student ID, returning null if absent."""
    return get_lesson_plan_service(student_id)


@mcp.tool()
def update_lesson_plan(
    student_id: str,
    scheduled_date: str | None = None,
    taught: str | None = None,
    homework: str | None = None,
    notes: str | None = None,
    clear_fields: list[Literal["scheduled_date", "taught", "homework", "notes"]]
    | None = None,
) -> dict:
    """Create or partially update a student's active lesson plan.

    Omitted values are preserved. scheduled_date is the sole explicit future schedule.
    Use clear_fields to intentionally clear values, including unscheduling with
    clear_fields=["scheduled_date"]. scheduled_date must be ISO YYYY-MM-DD.
    """
    return update_lesson_plan_service(
        student_id=student_id,
        scheduled_date=scheduled_date,
        taught=taught,
        homework=homework,
        notes=notes,
        clear_fields=clear_fields,
    )


@mcp.tool()
def list_student_materials(
    student_id: str,
    status_filter: Literal["all", "in_progress", "completed", "dropped"] = "all",
    item_type: Literal["piece", "method_book"] | None = None,
) -> dict:
    """List a student's pieces and method books by stable student ID.

    Use status_filter or item_type to narrow the teaching history. The returned
    material IDs are required for updates.
    """
    return list_student_materials_service(
        student_id=student_id,
        status_filter=status_filter,
        item_type=item_type,
    )


@mcp.tool()
def add_student_material(
    student_id: str,
    title: str,
    item_type: Literal["piece", "method_book"],
    composer_author: str | None = None,
    started_date: str | None = None,
    status: Literal["in_progress", "completed", "dropped"] = "in_progress",
    ended_date: str | None = None,
    notes: str | None = None,
) -> dict:
    """Add one distinct study period for a piece or method book.

    Dates are optional ISO YYYY-MM-DD values. completed means passed off;
    dropped means stopped without completion. Add another record instead of
    overwriting history when a student revisits the same material.
    """
    return add_student_material_service(
        student_id=student_id,
        title=title,
        item_type=item_type,
        composer_author=composer_author,
        started_date=started_date,
        status=status,
        ended_date=ended_date,
        notes=notes,
    )


@mcp.tool()
def update_student_material(
    student_id: str,
    material_id: str,
    title: str | None = None,
    item_type: Literal["piece", "method_book"] | None = None,
    composer_author: str | None = None,
    started_date: str | None = None,
    status: Literal["in_progress", "completed", "dropped"] | None = None,
    ended_date: str | None = None,
    notes: str | None = None,
    clear_fields: list[
        Literal["composer_author", "started_date", "ended_date", "notes"]
    ]
    | None = None,
) -> dict:
    """Partially update a material returned by list_student_materials.

    Omitted values are preserved. Use clear_fields for intentional nulls. Both
    IDs are required to prevent changing another student's similarly named item.
    """
    return update_student_material_service(
        student_id=student_id,
        material_id=material_id,
        title=title,
        item_type=item_type,
        composer_author=composer_author,
        started_date=started_date,
        status=status,
        ended_date=ended_date,
        notes=notes,
        clear_fields=clear_fields,
    )


@mcp.tool()
def get_payment_status(
    reference_date: str | None = None,
    student_id: str | None = None,
    status_filter: Literal["all", "paid", "unpaid"] = "all",
) -> dict:
    """Get weekly tuition status backed by explicit lesson or payment records.

    reference_date selects its Monday-Sunday week and defaults to today. Only active
    plan dates, completed lessons, or saved payment rows count. Travel fees are not included.
    """
    return get_payment_status_service(
        reference_date=reference_date,
        student_id=student_id,
        status_filter=status_filter,
    )


@mcp.tool()
def mark_payment(
    student_id: str,
    reference_date: str | None = None,
    paid: bool = True,
    paid_date: str | None = None,
    amount: float | None = None,
    notes: str | None = None,
    clear_notes: bool = False,
) -> dict:
    """Mark a student's weekly tuition paid or unpaid.

    reference_date selects the billing week and defaults to today. paid_date defaults
    to today when marking paid and is cleared when marking unpaid.
    """
    return mark_payment_service(
        student_id=student_id,
        reference_date=reference_date,
        paid=paid,
        paid_date=paid_date,
        amount=amount,
        notes=notes,
        clear_notes=clear_notes,
    )


@mcp.tool()
def list_lessons_this_week(reference_date: str | None = None) -> dict:
    """List explicitly scheduled active plans in a Monday-Sunday week.

    reference_date must be ISO YYYY-MM-DD and defaults to today in STUDIO_TIMEZONE.
    """
    return list_lessons_this_week_service(reference_date)


@mcp.tool()
def list_unpaid_students_this_week(reference_date: str | None = None) -> dict:
    """List this week's explicit lesson/payment records not marked paid.

    This includes unpaid lessons later in the same Monday-Sunday week. reference_date
    must be ISO YYYY-MM-DD and defaults to today in STUDIO_TIMEZONE.
    """
    return list_unpaid_students_this_week_service(reference_date)


def main() -> None:
    args = parse_args()
    init_db()
    mcp.settings.host = args.host
    mcp.settings.port = args.port
    if args.allowed_host:
        current_security = mcp.settings.transport_security
        mcp.settings.transport_security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[*current_security.allowed_hosts, *args.allowed_host],
            allowed_origins=current_security.allowed_origins,
        )
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
