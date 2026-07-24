import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import database
from routers import lessons, payments, students
from schemas import LessonCreate, StudentCreate, StudentUpdate


class PaymentScheduleTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "studio.db"
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_makeup_lesson_only_shifts_biweekly_cadence_forward(self):
        student = students.create_student(
            StudentCreate(
                name="Cadence Test",
                first_lesson_date=date(2026, 1, 7),
                lesson_interval="biweekly",
            )
        )

        def january_flags():
            month = next(
                item
                for item in payments.list_payments(student.id, 2026).months
                if item.month == "January"
            )
            return [week.lesson_week for week in month.weeks]

        self.assertEqual(january_flags(), [True, False, True, False])
        lessons.create_lesson(student.id, LessonCreate(date=date(2026, 1, 12)))
        self.assertEqual(january_flags(), [True, True, False, True])

    def test_explicit_null_clears_student_fields(self):
        student = students.create_student(
            StudentCreate(name="Clear Test", age=12, parent_name="Parent")
        )
        updated = students.update_student(
            student.id, StudentUpdate(age=None, parent_name=None)
        )
        self.assertIsNone(updated.age)
        self.assertIsNone(updated.parent_name)

    def test_future_lesson_weeks_are_upcoming_not_due(self):
        today = database.studio_today()
        first_lesson = today - timedelta(weeks=2)
        student = students.create_student(
            StudentCreate(name="Due Test", first_lesson_date=first_lesson)
        )
        dashboard = payments.list_payments(student.id, today.year)
        weeks = [week for month in dashboard.months for week in month.weeks]
        self.assertTrue(any(week.due for week in weeks))
        self.assertTrue(any(week.upcoming for week in weeks))
        self.assertTrue(all(not (week.due and week.upcoming) for week in weeks))


if __name__ == "__main__":
    unittest.main()
