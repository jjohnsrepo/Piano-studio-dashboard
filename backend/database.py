import calendar
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
DB_PATH = DATA_DIR / "studio.db"

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

MONTH_INDEX = {name: index for index, name in enumerate(MONTHS, start=1)}


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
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
