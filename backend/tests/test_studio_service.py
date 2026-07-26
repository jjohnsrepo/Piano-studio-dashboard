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
    get_lesson_plan,
    get_lessons_for_date_range,
    get_payment_status,
    get_student,
    list_lessons_this_week,
    list_unpaid_students_this_week,
    mark_payment,
    record_completed_lesson,
    record_lesson_and_plan_next,
    search_students,
    update_lesson_plan,
    update_student,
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

    def test_search_students_by_parent_and_get_full_profile(self):
        student = students.create_student(
            StudentCreate(
                name="Avery Stone",
                parent_name="Morgan Stone",
                age=11,
                first_lesson_date=date(2026, 7, 20),
                rate=65,
                lesson_length=60,
            )
        )

        search = search_students("morgan")
        profile = get_student(student.id)

        self.assertEqual(search["status"], "success")
        self.assertEqual(search["students"][0]["id"], student.id)
        self.assertEqual(profile["student"]["name"], "Avery Stone")
        self.assertEqual(profile["student"]["parent_name"], "Morgan Stone")
        self.assertEqual(profile["student"]["rate"], 65)
        self.assertEqual(get_student("missing")["status"], "not_found")
        self.assertEqual(search_students(limit=0)["status"], "validation_error")

    def test_update_student_partial_clear_and_validation(self):
        student = students.create_student(
            StudentCreate(
                name="Update Student",
                age=10,
                parent_name="Parent",
                first_lesson_date=date(2026, 7, 20),
                rate=50,
            )
        )

        updated = update_student(
            student.id,
            age=12,
            lesson_interval="biweekly",
            clear_fields=["parent_name", "rate"],
        )

        self.assertEqual(updated["status"], "success")
        self.assertEqual(updated["student"]["age"], 12)
        self.assertEqual(updated["student"]["lesson_interval"], "biweekly")
        self.assertIsNone(updated["student"]["parent_name"])
        self.assertIsNone(updated["student"]["rate"])
        self.assertEqual(update_student(student.id, age=0)["status"], "validation_error")
        self.assertEqual(
            update_student(student.id, age=12, clear_fields=["age"])["status"],
            "validation_error",
        )
        self.assertEqual(update_student(student.id)["status"], "validation_error")

    def test_lessons_for_date_range_supports_scheduled_and_completed_modes(self):
        weekly = self.add_student("Weekly Range")
        biweekly = self.add_student(
            "Biweekly Range",
            first_lesson_date=date(2026, 7, 13),
            lesson_interval="biweekly",
        )
        record_completed_lesson(
            weekly.id,
            lesson_date="2026-07-20",
            taught="Scales",
        )

        scheduled = get_lessons_for_date_range("2026-07-20", "2026-07-31")
        completed = get_lessons_for_date_range(
            "2026-07-01", "2026-07-31", kind="completed", student_id=weekly.id
        )

        self.assertEqual(scheduled["status"], "success")
        self.assertEqual(
            [(item["student_id"], item["lesson_date"]) for item in scheduled["lessons"]],
            [
                (weekly.id, "2026-07-20"),
                (biweekly.id, "2026-07-27"),
                (weekly.id, "2026-07-27"),
            ],
        )
        self.assertEqual(completed["count"], 1)
        self.assertEqual(completed["lessons"][0]["taught"], "Scales")
        self.assertEqual(
            get_lessons_for_date_range("2026-01-01", "2027-01-02")["status"],
            "validation_error",
        )
        self.assertEqual(
            get_lessons_for_date_range("2026-07-20", "2026-07-19")["status"],
            "validation_error",
        )

    def test_record_completed_lesson_is_retry_safe_and_optionally_clears_plan(self):
        student = self.add_student("Lesson Recorder")
        update_lesson_plan(
            student.id,
            scheduled_date="2026-07-20",
            taught="Scales",
        )
        arguments = {
            "student_id": student.id,
            "lesson_date": "2026-07-20",
            "taught": "Scales",
            "homework_assigned": "Practice slowly",
        }

        first = record_completed_lesson(**arguments)
        retry = record_completed_lesson(**arguments)
        conflict = record_completed_lesson(
            student.id,
            lesson_date="2026-07-20",
            taught="Different material",
        )

        self.assertEqual(first["status"], "success")
        self.assertEqual(retry["status"], "success")
        self.assertTrue(retry["already_recorded"])
        self.assertEqual(conflict["status"], "conflict")
        self.assertIsNotNone(get_lesson_plan(student.id)["plan"])

        cleared = record_completed_lesson(
            student.id,
            lesson_date="2026-07-27",
            taught="Arpeggios",
            clear_lesson_plan=True,
        )
        self.assertTrue(cleared["lesson_plan_cleared"])
        self.assertIsNone(get_lesson_plan(student.id)["plan"])

    def test_get_and_update_lesson_plan_support_partial_updates_and_clears(self):
        student = self.add_student("Plan Student")
        self.assertIsNone(get_lesson_plan(student.id)["plan"])

        created = update_lesson_plan(
            student.id,
            scheduled_date="2026-07-27",
            taught="Scales",
            homework="Pages 1-2",
        )
        updated = update_lesson_plan(student.id, notes="Bring theory book")
        cleared = update_lesson_plan(student.id, clear_fields=["homework"])

        self.assertEqual(created["status"], "success")
        self.assertEqual(updated["plan"]["taught"], "Scales")
        self.assertEqual(updated["plan"]["notes"], "Bring theory book")
        self.assertIsNone(cleared["plan"]["homework"])
        self.assertEqual(
            update_lesson_plan(student.id, clear_fields=["bad_field"])["status"],
            "validation_error",
        )

    def test_payment_status_and_mark_payment_support_corrections(self):
        paid_student = self.add_student(
            "Paid Through MCP", first_lesson_date=date(2026, 7, 24), rate=55
        )
        unpaid_student = self.add_student(
            "Unpaid Through MCP", first_lesson_date=date(2026, 7, 24), rate=60
        )

        marked = mark_payment(
            paid_student.id,
            reference_date="2026-07-20",
            paid=True,
            paid_date="2026-07-21",
            notes="Cash",
        )
        all_status = get_payment_status("2026-07-20")
        paid_status = get_payment_status("2026-07-20", status_filter="paid")
        unpaid_status = get_payment_status("2026-07-20", status_filter="unpaid")

        self.assertEqual(marked["payment"]["amount"], 55)
        self.assertEqual(all_status["count"], 2)
        self.assertEqual([item["student_id"] for item in paid_status["payments"]], [paid_student.id])
        self.assertEqual(
            [item["student_id"] for item in unpaid_status["payments"]],
            [unpaid_student.id],
        )

        corrected = mark_payment(
            paid_student.id,
            reference_date="2026-07-20",
            paid=False,
            clear_notes=True,
        )
        self.assertFalse(corrected["payment"]["paid"])
        self.assertIsNone(corrected["payment"]["paid_date"])
        self.assertIsNone(corrected["payment"]["notes"])

    def test_mark_payment_handles_week_that_crosses_month_boundary(self):
        student = self.add_student(
            "Month Boundary", first_lesson_date=date(2026, 7, 31), rate=70
        )

        result = mark_payment(
            student.id,
            reference_date="2026-08-01",
            paid_date="2026-08-01",
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["payment"]["week_start"], "2026-07-27")
        self.assertEqual(result["payment"]["month"], "July")
        self.assertEqual(
            get_payment_status("2026-08-01", student.id)["payments"][0]["paid"],
            True,
        )


if __name__ == "__main__":
    unittest.main()
