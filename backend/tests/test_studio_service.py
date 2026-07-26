import tempfile
import unittest
from datetime import date
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import database
from routers import payments, students
from schemas import PaymentUpdate, StudentCreate
from studio_service import (
    list_lessons_this_week,
    list_unpaid_students_this_week,
    record_lesson_and_plan_next,
)


class StudioServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "nested" / "studio.db"
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def add_student(
        self,
        name: str,
        first_lesson_date: date = date(2026, 7, 20),
        lesson_interval: str = "weekly",
        rate: float = 50,
    ):
        return students.create_student(
            StudentCreate(
                name=name,
                first_lesson_date=first_lesson_date,
                lesson_interval=lesson_interval,
                lesson_length=45,
                rate=rate,
            )
        )

    def test_records_completed_lesson_and_next_plan_atomically(self):
        self.add_student("Sarah Jones")

        result = record_lesson_and_plan_next(
            student_name="Sarah",
            lesson_date="2026-07-20",
            taught="D-major scales",
            homework_assigned="Sonatina pages 4-6",
            next_lesson_date="2026-07-27",
            planned_teaching="Arpeggios",
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["name_match"], "unique_first_name")
        with database.get_connection() as conn:
            lesson = conn.execute("SELECT * FROM lessons").fetchone()
            plan = conn.execute("SELECT * FROM lesson_plans").fetchone()
        self.assertEqual(lesson["taught"], "D-major scales")
        self.assertEqual(lesson["homework"], "Sonatina pages 4-6")
        self.assertEqual(plan["scheduled_date"], "2026-07-27")
        self.assertEqual(plan["taught"], "Arpeggios")

    def test_retry_does_not_duplicate_a_matching_lesson(self):
        self.add_student("Sarah Jones")
        arguments = {
            "student_name": "Sarah Jones",
            "lesson_date": "2026-07-20",
            "taught": "Scales",
            "homework_assigned": "Practice",
            "next_lesson_date": "2026-07-27",
            "planned_teaching": "Arpeggios",
        }
        first = record_lesson_and_plan_next(**arguments)
        second = record_lesson_and_plan_next(**arguments)

        self.assertEqual(first["status"], "success")
        self.assertEqual(second["status"], "already_recorded")
        with database.get_connection() as conn:
            lesson_count = conn.execute("SELECT COUNT(*) FROM lessons").fetchone()[0]
        self.assertEqual(lesson_count, 1)

    def test_conflicting_lesson_does_not_replace_plan(self):
        self.add_student("Sarah Jones")
        record_lesson_and_plan_next(
            student_name="Sarah Jones",
            lesson_date="2026-07-20",
            taught="Scales",
            next_lesson_date="2026-07-27",
            planned_teaching="Arpeggios",
        )

        conflict = record_lesson_and_plan_next(
            student_name="Sarah Jones",
            lesson_date="2026-07-20",
            taught="A different lesson",
            next_lesson_date="2026-08-03",
            planned_teaching="A different plan",
        )

        self.assertEqual(conflict["status"], "conflict")
        with database.get_connection() as conn:
            plan = conn.execute("SELECT * FROM lesson_plans").fetchone()
        self.assertEqual(plan["scheduled_date"], "2026-07-27")
        self.assertEqual(plan["taught"], "Arpeggios")

    def test_ambiguous_first_name_never_writes(self):
        self.add_student("Alex Kim")
        self.add_student("Alex Lee")

        result = record_lesson_and_plan_next(
            student_name="Alex",
            lesson_date="2026-07-20",
            taught="Scales",
            next_lesson_date="2026-07-27",
        )

        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(len(result["candidates"]), 2)
        with database.get_connection() as conn:
            lesson_count = conn.execute("SELECT COUNT(*) FROM lessons").fetchone()[0]
        self.assertEqual(lesson_count, 0)

    def test_lists_only_students_scheduled_in_selected_week(self):
        self.add_student("Weekly Student")
        self.add_student(
            "Off Week Student",
            first_lesson_date=date(2026, 7, 13),
            lesson_interval="biweekly",
        )

        result = list_lessons_this_week("2026-07-22")

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["week_start"], "2026-07-20")
        self.assertEqual([item["name"] for item in result["students"]], ["Weekly Student"])

    def test_unpaid_list_includes_upcoming_and_excludes_paid_students(self):
        unpaid = self.add_student(
            "Unpaid Student", first_lesson_date=date(2026, 7, 24), rate=60
        )
        paid = self.add_student(
            "Paid Student", first_lesson_date=date(2026, 7, 24), rate=55
        )
        payments.upsert_payment(
            paid.id,
            2026,
            "July",
            3,
            PaymentUpdate(paid=True, paid_date=date(2026, 7, 20), amount=55),
        )

        result = list_unpaid_students_this_week("2026-07-20")

        self.assertEqual(result["status"], "success")
        self.assertEqual([item["id"] for item in result["students"]], [unpaid.id])
        self.assertEqual(result["students"][0]["amount"], 60)
        self.assertFalse(result["students"][0]["overdue_as_of_reference_date"])


if __name__ == "__main__":
    unittest.main()
