"""Reset the local database with synthetic data for reviewing the dashboard."""

import argparse
import uuid
from datetime import timedelta

from database import (
    MONTHS,
    get_connection,
    init_db,
    studio_today,
    weeks_for_month,
)


def monday(d):
    return d - timedelta(days=d.weekday())


def add_student(conn, name, first_lesson_date, *, rate, interval="weekly", out_of_range=False, travel_fee=None):
    student_id = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO students (
            id, name, age, parent_name, first_lesson_date, rate, lesson_length,
            out_of_teaching_range, travel_fee_amount, lesson_interval
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            student_id, name, 10, "Demo Parent", first_lesson_date.isoformat(), rate,
            45, int(out_of_range), travel_fee, interval,
        ),
    )
    return student_id


def add_lesson(conn, student_id, lesson_date, taught):
    conn.execute(
        "INSERT INTO lessons (id, student_id, date, taught, homework, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), student_id, lesson_date.isoformat(), taught, "Demo practice", "Synthetic demo record"),
    )


def add_payment(conn, student_id, week_def, *, paid, amount, paid_date=None, notes=None):
    week_start = week_def["week_start"]
    year = int(week_start[:4])
    month = MONTHS[int(week_start[5:7]) - 1]
    conn.execute(
        """INSERT INTO payments (
            id, student_id, year, month, week, week_start, paid, paid_date, amount, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            str(uuid.uuid4()), student_id, year, month, week_def["week"], week_start,
            int(paid), paid_date.isoformat() if paid_date else None, amount, notes,
        ),
    )


def add_plan(conn, student_id, scheduled_date, taught):
    conn.execute(
        """INSERT INTO lesson_plans (
               id, student_id, scheduled_date, taught, homework, notes, updated_at
           ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            str(uuid.uuid4()),
            student_id,
            scheduled_date.isoformat(),
            taught,
            "Demo practice goal",
            "Synthetic demo plan",
            f"{studio_today().isoformat()}T12:00:00+00:00",
        ),
    )


def week_def_for(week_start):
    for week_def in weeks_for_month(week_start.year, MONTHS[week_start.month - 1]):
        if week_def["week_start"] == week_start.isoformat():
            return week_def
    return None


def seed_demo_data():
    init_db()
    today = studio_today()
    this_monday = monday(today)

    with get_connection() as conn:
        for table in ("student_notes", "lesson_plans", "travel_fees", "payments", "lessons", "students"):
            conn.execute(f"DELETE FROM {table}")

        avery = add_student(
            conn, "Avery Chen", this_monday - timedelta(weeks=16) + timedelta(days=1), rate=55
        )
        mateo = add_student(
            conn, "Mateo Ortiz", this_monday - timedelta(weeks=18) + timedelta(days=2),
            rate=65, interval="biweekly",
        )
        nora = add_student(
            conn, "Nora Patel", this_monday - timedelta(weeks=12) + timedelta(days=3),
            rate=70, out_of_range=True, travel_fee=25,
        )
        future = add_student(
            conn, "Sofia Brooks", this_monday + timedelta(weeks=6) + timedelta(days=1), rate=50
        )

        add_plan(conn, avery, this_monday + timedelta(days=1), "Scales and repertoire")
        add_plan(
            conn,
            mateo,
            this_monday + timedelta(weeks=2, days=4),
            "Rhythm and sight reading",
        )
        add_plan(
            conn,
            nora,
            this_monday + timedelta(weeks=1, days=3),
            "Recital preparation",
        )

        for student_id, amount, lesson_day in (
            (avery, 55, 1),
            (mateo, 65, 4),
            (nora, 70, 3),
        ):
            for weeks_ago, paid in ((6, True), (4, True), (2, False)):
                week_start = this_monday - timedelta(weeks=weeks_ago)
                week_def = week_def_for(week_start)
                if week_def:
                    add_lesson(
                        conn,
                        student_id,
                        week_start + timedelta(days=lesson_day),
                        "Synthetic completed lesson",
                    )
                    add_payment(
                        conn, student_id, week_def, paid=paid, amount=amount,
                        paid_date=week_start + timedelta(days=2) if paid else None,
                        notes="Demo payment" if paid else "Awaiting payment",
                    )

        for offset, paid in ((-1, True), (0, False), (1, False)):
            month_date = (today.replace(day=1) + timedelta(days=32 * offset)).replace(day=1)
            conn.execute(
                """INSERT INTO travel_fees (id, student_id, year, month, paid, paid_date, amount, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()), nora, month_date.year, MONTHS[month_date.month - 1], int(paid),
                    month_date.isoformat() if paid else None, 25, "Demo travel fee",
                ),
            )

        conn.execute(
            "INSERT INTO student_notes (id, student_id, date, note) VALUES (?, ?, ?, ?)",
            (str(uuid.uuid4()), avery, today.isoformat(), "Welcome to the synthetic demo studio."),
        )
        conn.commit()

    print("Seeded synthetic demo data for Avery Chen, Mateo Ortiz, Nora Patel, and Sofia Brooks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="Delete the local database contents before seeding")
    args = parser.parse_args()
    if not args.reset:
        parser.error("--reset is required because this command replaces all local studio data")
    seed_demo_data()
