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


def lesson_step_days(lesson_interval: str) -> int:
    return 14 if lesson_interval == "biweekly" else 7


def get_schedule_anchors(conn, student_id: str, first_lesson_date: Optional[str]) -> list[date]:
    """Return forward-only cadence anchors, including the currently active plan.

    An anchor applies from its calendar week onwards.  Keeping every recorded
    lesson here prevents a later make-up lesson from rewriting earlier billing
    periods.
    """
    if not first_lesson_date:
        return []
    anchors = [date.fromisoformat(first_lesson_date)]
    rows = conn.execute(
        "SELECT date FROM lessons WHERE student_id = ? ORDER BY date", (student_id,)
    ).fetchall()
    anchors.extend(date.fromisoformat(row["date"]) for row in rows)
    plan = conn.execute(
        "SELECT scheduled_date FROM lesson_plans WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if plan and plan["scheduled_date"]:
        anchors.append(date.fromisoformat(plan["scheduled_date"]))
    return sorted(set(anchors))


def anchor_for_week(week_start: date, anchors: list[date], first_lesson_date: str) -> date:
    applicable = [anchor for anchor in anchors if anchor - timedelta(days=anchor.weekday()) <= week_start]
    return applicable[-1] if applicable else date.fromisoformat(first_lesson_date)


def is_lesson_week(
    week_start: date,
    first_lesson_date: str,
    lesson_interval: str = "weekly",
    anchors: Optional[list[date]] = None,
) -> bool:
    start = date.fromisoformat(first_lesson_date)
    first_week_start = start - timedelta(days=start.weekday())
    if week_start < first_week_start:
        return False
    if lesson_interval == "biweekly":
        anchor = anchor_for_week(week_start, anchors or [start], first_lesson_date)
        anchor_week_start = anchor - timedelta(days=anchor.weekday())
        weeks_since = (week_start - anchor_week_start).days // 7
        return weeks_since % 2 == 0
    return True


def lesson_date_for_week(
    week_start: date,
    first_lesson_date: str,
    anchors: Optional[list[date]] = None,
) -> date:
    anchor = anchor_for_week(week_start, anchors or [date.fromisoformat(first_lesson_date)], first_lesson_date)
    return week_start + timedelta(days=anchor.weekday())


def due_weeks_up_to(
    first_lesson_date: Optional[str],
    through: Optional[date] = None,
    lesson_interval: str = "weekly",
    anchors: Optional[list[date]] = None,
) -> list[tuple[int, str, dict]]:
    """Billing weeks with a scheduled lesson from first lesson through the current week."""
    if not first_lesson_date:
        return []

    start = date.fromisoformat(first_lesson_date)
    first_week_start = start - timedelta(days=start.weekday())
    today = through or studio_today()
    current_week_start = today - timedelta(days=today.weekday())

    result: list[tuple[int, str, dict]] = []
    for year in range(first_week_start.year, today.year + 1):
        for month in MONTHS:
            month_num = MONTH_INDEX[month]
            if year == first_week_start.year and month_num < first_week_start.month:
                continue
            if year == today.year and month_num > today.month:
                continue
            for week_def in weeks_for_month(year, month):
                week_start = date.fromisoformat(week_def["week_start"])
                if week_start < first_week_start:
                    continue
                if week_start > current_week_start:
                    continue
                if not is_lesson_week(
                    week_start,
                    first_lesson_date,
                    lesson_interval,
                    anchors,
                ):
                    continue
                result.append((year, month, week_def))
    return result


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
                out_of_teaching_range INTEGER NOT NULL DEFAULT 0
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
