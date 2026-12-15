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
    add_student_material,
    archive_student,
    get_lesson_plan,
    get_lessons_for_date_range,
    get_payment_status,
    get_student,
    get_student_status_history,
    list_lessons_this_week,
    list_student_materials,
    list_unpaid_students_this_week,
    mark_payment,
    record_completed_lesson,
    record_lesson_and_plan_next,
    restore_student,
    search_students,
    update_lesson_plan,
    update_student_material,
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
        student = self.add_student("Sarah Jones")
        update_lesson_plan(
            student.id,
            scheduled_date="2026-07-20",
            taught="Old active plan",
        )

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

    def test_material_tools_preserve_distinct_history_and_validate_ownership(self):
        student = self.add_student("Repertoire Student")
        other = self.add_student("Other Student")
        first = add_student_material(
            student.id,
            title="Minuet in G",
            item_type="piece",
            started_date="2026-01-01",
        )
        second = add_student_material(
            student.id,
            title="Minuet in G",
            item_type="piece",
            status="dropped",
            ended_date="2025-12-01",
        )
        book = add_student_material(
            student.id,
            title="Piano Adventures",
            item_type="method_book",
            status="completed",
        )

        self.assertEqual(first["status"], "success")
        self.assertEqual(second["status"], "success")
        self.assertEqual(book["status"], "success")
        pieces = list_student_materials(student.id, item_type="piece")
        self.assertEqual(pieces["count"], 2)

        completed = update_student_material(
            student.id,
            first["material"]["id"],
            status="completed",
            ended_date="2026-02-01",
            clear_fields=["started_date"],
        )
        self.assertEqual(completed["status"], "success")
        self.assertIsNone(completed["material"]["started_date"])
        self.assertEqual(
            list_student_materials(student.id, status_filter="completed")["count"],
            2,
        )

        wrong_owner = update_student_material(
            other.id,
            first["material"]["id"],
            notes="Should not update",
        )
        self.assertEqual(wrong_owner["status"], "not_found")
        self.assertEqual(
            add_student_material(student.id, "Invalid", "piece", ended_date="2026-01-01")["status"],
            "validation_error",
        )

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
        scheduled = self.add_student("Weekly Student")
        metadata_only = self.add_student(
            "Off Week Student",
            first_lesson_date=date(2026, 7, 13),
            lesson_interval="biweekly",
        )
        update_lesson_plan(scheduled.id, scheduled_date="2026-07-22")

        result = list_lessons_this_week("2026-07-22")

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["week_start"], "2026-07-20")
        self.assertEqual([item["name"] for item in result["students"]], ["Weekly Student"])
        self.assertNotIn(metadata_only.id, [item["id"] for item in result["students"]])

    def test_unpaid_list_includes_upcoming_and_excludes_paid_students(self):
        unpaid = self.add_student(
            "Unpaid Student", first_lesson_date=date(2026, 7, 24), rate=60
        )
        paid = self.add_student(
            "Paid Student", first_lesson_date=date(2026, 7, 24), rate=55
        )
        update_lesson_plan(unpaid.id, scheduled_date="2026-07-24")
        update_lesson_plan(paid.id, scheduled_date="2026-07-24")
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
        self.assertIsNone(profile["student"]["next_lesson_date"])
        self.assertFalse(profile["student"]["next_lesson_overdue"])
        self.assertEqual(get_student("missing")["status"], "not_found")
        self.assertEqual(search_students(limit=0)["status"], "validation_error")

        overdue_date = (database.studio_today() - date.resolution).isoformat()
        update_lesson_plan(student.id, scheduled_date=overdue_date)
        overdue_profile = get_student(student.id)["student"]
        self.assertEqual(overdue_profile["next_lesson_date"], overdue_date)
        self.assertTrue(overdue_profile["next_lesson_overdue"])
        self.assertTrue(search_students("morgan")["students"][0]["next_lesson_overdue"])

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
        update_lesson_plan(weekly.id, scheduled_date="2026-07-27")
        update_lesson_plan(biweekly.id, scheduled_date="2026-07-28")

        scheduled = get_lessons_for_date_range("2026-07-20", "2026-07-31")
        completed = get_lessons_for_date_range(
            "2026-07-01", "2026-07-31", kind="completed", student_id=weekly.id
        )

        self.assertEqual(scheduled["status"], "success")
        self.assertEqual(
            [(item["student_id"], item["lesson_date"]) for item in scheduled["lessons"]],
            [
                (weekly.id, "2026-07-27"),
                (biweekly.id, "2026-07-28"),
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
        self.assertTrue(first["lesson_plan_cleared"])
        self.assertIsNone(get_lesson_plan(student.id)["plan"])

        update_lesson_plan(
            student.id,
            scheduled_date="2026-08-03",
            taught="Future material",
        )
        backfilled = record_completed_lesson(
            student.id,
            lesson_date="2026-07-27",
            taught="Arpeggios",
        )
        self.assertFalse(backfilled["lesson_plan_cleared"])
        self.assertEqual(
            get_lesson_plan(student.id)["plan"]["scheduled_date"], "2026-08-03"
        )

        cleared = record_completed_lesson(
            student.id,
            lesson_date="2026-07-28",
            taught="Sight reading",
            clear_lesson_plan=True,
        )
        self.assertTrue(cleared["lesson_plan_cleared"])
        self.assertIsNone(get_lesson_plan(student.id)["plan"])

    def test_record_completed_lesson_uses_plan_details_and_retry_stays_safe(self):
        student = self.add_student("Plan Detail Recorder")
        update_lesson_plan(
            student.id,
            scheduled_date="2026-07-20",
            taught="Planned scales",
            homework="Planned practice",
        )

        first = record_completed_lesson(student.id, lesson_date="2026-07-20")
        retry = record_completed_lesson(student.id, lesson_date="2026-07-20")

        self.assertEqual(first["status"], "success")
        self.assertEqual(first["lesson"]["taught"], "Planned scales")
        self.assertTrue(first["lesson_plan_cleared"])
        self.assertEqual(retry["status"], "success")
        self.assertTrue(retry["already_recorded"])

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
        unscheduled = update_lesson_plan(student.id, clear_fields=["scheduled_date"])

        self.assertEqual(created["status"], "success")
        self.assertEqual(updated["plan"]["taught"], "Scales")
        self.assertEqual(updated["plan"]["notes"], "Bring theory book")
        self.assertIsNone(cleared["plan"]["homework"])
        self.assertIsNone(unscheduled["plan"]["scheduled_date"])
        self.assertEqual(unscheduled["plan"]["taught"], "Scales")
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
        update_lesson_plan(paid_student.id, scheduled_date="2026-07-24")
        update_lesson_plan(unpaid_student.id, scheduled_date="2026-07-24")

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

        update_lesson_plan(paid_student.id, clear_fields=["scheduled_date"])
        payment_only = get_payment_status(
            "2026-07-20", paid_student.id, status_filter="unpaid"
        )
        self.assertEqual(payment_only["count"], 1)
        self.assertTrue(payment_only["payments"][0]["payment_record_exists"])
        self.assertEqual(payment_only["payments"][0]["lesson_dates"], [])

    def test_mark_payment_handles_week_that_crosses_month_boundary(self):
        student = self.add_student(
            "Month Boundary", first_lesson_date=date(2026, 7, 31), rate=70
        )
        update_lesson_plan(student.id, scheduled_date="2026-07-31")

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

    def test_new_year_display_uses_lesson_year_but_mcp_keeps_monday_billing_key(self):
        student = self.add_student("New Year Boundary")
        update_lesson_plan(student.id, scheduled_date="2027-01-01")

        prior_year = payments.list_payments(student.id, 2026)
        next_year = payments.list_payments(student.id, 2027)
        prior_weeks = [week for month in prior_year.months for week in month.weeks]
        next_weeks = [week for month in next_year.months for week in month.weeks]
        mcp_status = get_payment_status("2027-01-01", student.id)

        self.assertEqual(prior_weeks, [])
        self.assertEqual([week.week_start.isoformat() for week in next_weeks], ["2026-12-28"])
        self.assertEqual(next_weeks[0].billing_year, 2026)
        self.assertEqual(next_weeks[0].billing_month, "December")
        self.assertEqual(mcp_status["week_start"], "2026-12-28")
        self.assertEqual(mcp_status["payments"][0]["year"], 2026)

    def test_archived_students_are_searchable_on_request_but_suspended_from_active_tools(self):
        student = self.add_student("Archived Service Student")
        update_lesson_plan(student.id, scheduled_date="2026-07-24", taught="Preserved plan")

        archived = archive_student(student.id, "Studio break")
        self.assertEqual(archived["status"], "success")
        self.assertTrue(archived["student"]["is_archived"])
        self.assertEqual(search_students("Archived Service")["count"], 0)
        self.assertEqual(
            search_students("Archived Service", status_filter="archived")["count"], 1
        )
        self.assertEqual(
            get_lessons_for_date_range("2026-07-20", "2026-07-26")["count"], 0
        )
        self.assertEqual(get_payment_status("2026-07-24")["count"], 0)
        self.assertEqual(update_student(student.id, age=12)["status"], "conflict")
        self.assertEqual(update_lesson_plan(student.id, taught="Blocked")["status"], "conflict")
        self.assertEqual(
            record_completed_lesson(student.id, "2026-07-24", taught="Blocked")["status"],
            "conflict",
        )
        self.assertEqual(
            add_student_material(student.id, "Blocked", "piece")["status"],
            "conflict",
        )
        history = get_student_status_history(student.id)
        self.assertEqual(history["events"][0]["source"], "mcp")
        self.assertEqual(history["events"][0]["reason"], "Studio break")

        restored = restore_student(student.id)
        self.assertEqual(restored["status"], "success")
        self.assertEqual(
            get_lessons_for_date_range("2026-07-20", "2026-07-26")["count"], 1
        )
        self.assertEqual(get_student_status_history(student.id)["count"], 2)


if __name__ == "__main__":
    unittest.main()
