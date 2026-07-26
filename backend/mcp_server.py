"""Local stdio MCP server for the Piano Studio Dashboard."""

import argparse
import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from database import init_db
from studio_service import (
    list_lessons_this_week as list_lessons_this_week_service,
    list_unpaid_students_this_week as list_unpaid_students_this_week_service,
    record_lesson_and_plan_next as record_lesson_and_plan_next_service,
)

mcp = FastMCP(
    "Piano Studio Dashboard",
    stateless_http=True,
    json_response=True,
    instructions=(
        "Local tools for a piano teacher. Use record_lesson_and_plan_next only after the "
        "teacher says a lesson has finished. Dates passed to tools must be ISO YYYY-MM-DD. "
        "If a write returns ambiguous, not_found, conflict, or validation_error, do not retry "
        "with a guess; explain the issue and ask the teacher to clarify."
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
def list_lessons_this_week(reference_date: str | None = None) -> dict:
    """List students with lessons in a Monday-Sunday week.

    reference_date must be ISO YYYY-MM-DD and defaults to today in STUDIO_TIMEZONE.
    """
    return list_lessons_this_week_service(reference_date)


@mcp.tool()
def list_unpaid_students_this_week(reference_date: str | None = None) -> dict:
    """List this week's scheduled students whose weekly payment is not marked paid.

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
