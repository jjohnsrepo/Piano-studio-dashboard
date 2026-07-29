import calendar
import os
import sqlite3
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

DATA_DIR = Path(__file__).parent / "data"
DB_PATH = Path(os.getenv("PIANO_STUDIO_DB_PATH", DATA_DIR / "studio.db")).expanduser()

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

MONTH_INDEX = {name: index for index, name in enumerate(MONTHS, start=1)}


def studio_today() -> date:
    """Today's date in the studio's configured timezone."""
    timezone_name = os.getenv("STUDIO_TIMEZONE", "America/New_York")
    try:
        return date.today() if timezone_name == "local" else datetime.now(ZoneInfo(timezone_name)).date()
    except Exception as exc:
        raise RuntimeError(f"Invalid STUDIO_TIMEZONE: {timezone_name}") from exc


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _format_week_label(week_num: int, start: date, end: date) -> str:
    if start.month == end.month:
        abbr = start.strftime("%b")
        return f"Week {week_num} ({abbr} {start.day}–{end.day})"
    return (
        f"Week {week_num} ({start.strftime('%b')} {start.day}–"
        f"{end.strftime('%b')} {end.day})"
    )


def weeks_for_month(year: int, month_name: str) -> list[dict]:
    """Calendar weeks (Mon–Sun) assigned to the month where the week starts."""
    month_num = MONTH_INDEX[month_name]
    _, days_in_month = calendar.monthrange(year, month_num)
    first = date(year, month_num, 1)
    last = date(year, month_num, days_in_month)

    weeks = []
    week_num = 1
    current = first
    while current.weekday() != 0:
        current += timedelta(days=1)

    while current <= last:
        week_end = current + timedelta(days=6)
        weeks.append(
            {
                "week": week_num,
                "week_start": current.isoformat(),
                "week_end": week_end.isoformat(),
                "label": _format_week_label(week_num, current, week_end),
            }
        )
        current += timedelta(days=7)
        week_num += 1

    return weeks


def weeks_for_year(year: int) -> int:
    return sum(len(weeks_for_month(year, month)) for month in MONTHS)


def get_scheduled_lesson_date(conn, student_id: str) -> Optional[date]:
    """Return the one explicitly scheduled next lesson, if present."""
    row = conn.execute(
        "SELECT scheduled_date FROM lesson_plans WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if row is None or not row["scheduled_date"]:
        return None
    return date.fromisoformat(row["scheduled_date"])


def explicit_lesson_dates(
    conn,
    student_id: str,
    start: Optional[date] = None,
    end: Optional[date] = None,
) -> list[date]:
    """Return completed lesson dates plus the active explicitly scheduled date."""
    clauses = ["student_id = ?"]
    values: list[object] = [student_id]
    if start is not None:
        clauses.append("date >= ?")
        values.append(start.isoformat())
    if end is not None:
        clauses.append("date <= ?")
        values.append(end.isoformat())
    rows = conn.execute(
        f"SELECT date FROM lessons WHERE {' AND '.join(clauses)}",
        values,
    ).fetchall()
    dates = {date.fromisoformat(row["date"]) for row in rows}
    student = conn.execute(
        "SELECT archived_at FROM students WHERE id = ?", (student_id,)
    ).fetchone()
    scheduled = (
        get_scheduled_lesson_date(conn, student_id)
        if student is not None and student["archived_at"] is None
        else None
    )
    if scheduled is not None:
        if (start is None or scheduled >= start) and (end is None or scheduled <= end):
            dates.add(scheduled)
    return sorted(dates)


def explicit_lesson_dates_for_week(conn, student_id: str, week_start: date) -> list[date]:
    return explicit_lesson_dates(
        conn,
        student_id,
        start=week_start,
        end=week_start + timedelta(days=6),
    )


def _payment_row_week_start(row) -> Optional[date]:
    if row["week_start"]:
        return date.fromisoformat(row["week_start"])
    if row["month"] not in MONTH_INDEX:
        return None
    week_meta = next(
        (
            item
            for item in weeks_for_month(row["year"], row["month"])
            if item["week"] == row["week"]
        ),
        None,
    )
    return date.fromisoformat(week_meta["week_start"]) if week_meta else None


def has_overdue_payments(conn, student_id: str, as_of: Optional[date] = None) -> bool:
    """Check unpaid completed lessons dated on or before the reference date.

    Active lesson plans are intentionally excluded: a stale plan has its own
    scheduled-lesson warning and does not become a payment debt until the
    lesson is recorded as completed. Saved legacy payment rows remain overdue
    after their week ends so existing bookkeeping records keep their meaning.
    """
    reference = as_of or studio_today()
    rows = conn.execute(
        """SELECT date FROM lessons
           WHERE student_id = ? AND date <= ?
           ORDER BY date""",
        (student_id, reference.isoformat()),
    ).fetchall()
    completed_dates = [date.fromisoformat(row["date"]) for row in rows]
    for lesson_date in completed_dates:
        week_info = week_def_for_date(lesson_date)
        if week_info is None:
            continue
        year, month, week_meta = week_info
        if not is_week_paid(conn, student_id, year, month, week_meta):
            return True

    unpaid_rows = conn.execute(
        "SELECT * FROM payments WHERE student_id = ? AND paid = 0",
        (student_id,),
    ).fetchall()
    completed_week_starts = {
        lesson_date - timedelta(days=lesson_date.weekday())
        for lesson_date in completed_dates
    }
    for row in unpaid_rows:
        week_start = _payment_row_week_start(row)
        if week_start is None or week_start in completed_week_starts:
            continue
        if week_start + timedelta(days=6) < reference:
            return True
    return False


def is_week_paid(conn, student_id: str, year: int, month: str, week_meta: dict) -> bool:
    row = conn.execute(
        "SELECT paid FROM payments WHERE student_id = ? AND week_start = ?",
        (student_id, week_meta["week_start"]),
    ).fetchone()
    if row is not None:
        return bool(row["paid"])
    row = conn.execute(
        """SELECT paid FROM payments
           WHERE student_id = ? AND year = ? AND month = ? AND week = ?""",
        (student_id, year, month, week_meta["week"]),
    ).fetchone()
    return bool(row and row["paid"])


def week_def_for_date(d: date) -> Optional[tuple[int, str, dict]]:
    week_start = d - timedelta(days=d.weekday())
    year = week_start.year
    month_name = MONTHS[week_start.month - 1]
    for week_def in weeks_for_month(year, month_name):
        if week_def["week_start"] == week_start.isoformat():
            return year, month_name, week_def
    return None


def _migrate_payments_table(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(payments)").fetchall()}
    if not cols:
        return
    if "week" not in cols:
        conn.executescript("""
            CREATE TABLE payments_new (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                year INTEGER NOT NULL,
                month TEXT NOT NULL,
                week INTEGER NOT NULL DEFAULT 1,
                week_start TEXT,
                paid INTEGER NOT NULL DEFAULT 0,
                paid_date TEXT,
                amount REAL,
                notes TEXT,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                UNIQUE(student_id, year, month, week)
            );

            INSERT INTO payments_new (
                id, student_id, year, month, week, paid, paid_date, amount, notes
            )
            SELECT id, student_id, year, month, 1, paid, paid_date, amount, notes
            FROM payments;

            DROP TABLE payments;
            ALTER TABLE payments_new RENAME TO payments;
        """)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(payments)").fetchall()}

    if "week_start" not in cols:
        conn.execute("ALTER TABLE payments ADD COLUMN week_start TEXT")

    rows = conn.execute(
        "SELECT id, year, month, week FROM payments WHERE week_start IS NULL"
    ).fetchall()
    for row in rows:
        week_defs = weeks_for_month(row["year"], row["month"])
        match = next((w for w in week_defs if w["week"] == row["week"]), None)
        if match:
            conn.execute(
                "UPDATE payments SET week_start = ? WHERE id = ?",
                (match["week_start"], row["id"]),
            )


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS students (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                age INTEGER,
                parent_name TEXT,
                first_lesson_date TEXT,
                rate REAL,
                lesson_length INTEGER,
                out_of_teaching_range INTEGER NOT NULL DEFAULT 0,
                archived_at TEXT
            );

            CREATE TABLE IF NOT EXISTS lessons (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                date TEXT NOT NULL,
                taught TEXT,
                homework TEXT,
                notes TEXT,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                year INTEGER NOT NULL,
                month TEXT NOT NULL,
                week INTEGER NOT NULL DEFAULT 1,
                week_start TEXT,
                paid INTEGER NOT NULL DEFAULT 0,
                paid_date TEXT,
                amount REAL,
                notes TEXT,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                UNIQUE(student_id, year, month, week)
            );

            CREATE TABLE IF NOT EXISTS student_notes (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                date TEXT NOT NULL,
                note TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS student_materials (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                title TEXT NOT NULL,
                item_type TEXT NOT NULL CHECK (item_type IN ('piece', 'method_book')),
                composer_author TEXT,
                started_date TEXT,
                status TEXT NOT NULL DEFAULT 'in_progress'
                    CHECK (status IN ('in_progress', 'completed', 'dropped')),
                ended_date TEXT,
                notes TEXT,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_student_materials_student_status
                ON student_materials(student_id, status);

            CREATE TABLE IF NOT EXISTS student_status_events (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                event_type TEXT NOT NULL CHECK (event_type IN ('archived', 'restored')),
                occurred_at TEXT NOT NULL,
                source TEXT NOT NULL CHECK (source IN ('web', 'mcp')),
                reason TEXT,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_student_status_events_student_time
                ON student_status_events(student_id, occurred_at DESC);

            CREATE TABLE IF NOT EXISTS lesson_plans (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL UNIQUE,
                scheduled_date TEXT,
                taught TEXT,
                homework TEXT,
                notes TEXT,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS travel_fees (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                year INTEGER NOT NULL,
                month TEXT NOT NULL,
                paid INTEGER NOT NULL DEFAULT 0,
                paid_date TEXT,
                amount REAL,
                notes TEXT,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                UNIQUE(student_id, year, month)
            );
        """)
        _migrate_payments_table(conn)
        _migrate_lesson_plans_table(conn)
        _migrate_student_billing_fields(conn)
        _migrate_student_archive_fields(conn)
        _migrate_travel_fees_table(conn)
        conn.commit()


def _migrate_student_billing_fields(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(students)").fetchall()}
    if "rate" not in cols:
        conn.execute("ALTER TABLE students ADD COLUMN rate REAL")
    if "lesson_length" not in cols:
        conn.execute("ALTER TABLE students ADD COLUMN lesson_length INTEGER")
    if "out_of_teaching_range" not in cols:
        conn.execute(
            "ALTER TABLE students ADD COLUMN out_of_teaching_range INTEGER NOT NULL DEFAULT 0"
        )
    if "travel_fee_amount" not in cols:
        conn.execute("ALTER TABLE students ADD COLUMN travel_fee_amount REAL")
    if "lesson_interval" not in cols:
        conn.execute(
            "ALTER TABLE students ADD COLUMN lesson_interval TEXT NOT NULL DEFAULT 'weekly'"
        )


def _migrate_student_archive_fields(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(students)").fetchall()}
    if "archived_at" not in cols:
        conn.execute("ALTER TABLE students ADD COLUMN archived_at TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_students_archived_at ON students(archived_at)"
    )

def _migrate_travel_fees_table(conn: sqlite3.Connection) -> None:
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if "travel_fees" in tables:
        return
    conn.execute("""
        CREATE TABLE travel_fees (
            id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL,
            year INTEGER NOT NULL,
            month TEXT NOT NULL,
            paid INTEGER NOT NULL DEFAULT 0,
            paid_date TEXT,
            amount REAL,
            notes TEXT,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
            UNIQUE(student_id, year, month)
        )
    """)


def _migrate_lesson_plans_table(conn: sqlite3.Connection) -> None:
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if "lesson_plans" in tables:
        return
    conn.execute("""
        CREATE TABLE lesson_plans (
            id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL UNIQUE,
            scheduled_date TEXT,
            taught TEXT,
            homework TEXT,
            notes TEXT,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
    """)
