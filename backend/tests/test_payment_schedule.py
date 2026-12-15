import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import database
from main import app
from routers import lesson_plans, lessons, payments, students
from schemas import (
    LessonCreate,
    LessonPlanUpdate,
    LessonUpdate,
    PaymentUpdate,
    StudentCreate,
    StudentUpdate,
)


class PaymentScheduleTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "studio.db"
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_recurrence_metadata_does_not_create_lesson_or_payment_weeks(self):
        student = students.create_student(
            StudentCreate(
                name="Metadata Only",
                first_lesson_date=date(2020, 1, 7),
                lesson_interval="biweekly",
            )
        )

        profile = students.get_student(student.id)
        dashboard = payments.list_payments(student.id, database.studio_today().year)
        weeks = [week for month in dashboard.months for week in month.weeks]

        self.assertIsNone(profile.next_lesson_date)
        self.assertFalse(profile.next_lesson_overdue)
        self.assertEqual(weeks, [])
        self.assertEqual(len(dashboard.months), 12)

    def test_explicit_completed_and_scheduled_dates_drive_payment_weeks(self):
        today = database.studio_today()
        completed_date = today - timedelta(weeks=2)
        scheduled_date = today + timedelta(weeks=2)
        student = students.create_student(StudentCreate(name="Explicit Schedule"))
        lessons.create_lesson(
            student.id,
            LessonCreate(date=completed_date, taught="Scales"),
        )
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(scheduled_date=scheduled_date, taught="Arpeggios"),
        )

        dashboards = {
            year: payments.list_payments(student.id, year)
            for year in {completed_date.year, scheduled_date.year}
        }
        weeks = [
            week
            for dashboard in dashboards.values()
            for month in dashboard.months
            for week in month.weeks
        ]

        self.assertTrue(any(week.lesson_week and week.due for week in weeks))
        self.assertTrue(any(week.lesson_week and week.upcoming for week in weeks))
        self.assertTrue(all(not (week.due and week.upcoming) for week in weeks))
        self.assertEqual(len(weeks), 2)

    def test_payment_dashboard_exposes_actual_lesson_dates_and_preserves_week_keys(self):
        student = students.create_student(StudentCreate(name="Saturday Lesson", rate=22))
        for day in (date(2026, 12, 1), date(2026, 12, 12)):
            lessons.create_lesson(student.id, LessonCreate(date=day, taught="Performance"))

        with TestClient(app) as client:
            response = client.get(f"/api/students/{student.id}/payments?year=2026")
            self.assertEqual(response.status_code, 200)
            months = {month["month"]: month for month in response.json()["months"]}
            self.assertEqual(months["November"]["weeks"], [])
            boundary_week, december_week = months["December"]["weeks"]
            self.assertEqual(boundary_week["lesson_dates"], ["2026-12-01"])
            self.assertEqual(boundary_week["week_start"], "2026-11-30")
            self.assertEqual(boundary_week["billing_month"], "November")
            self.assertEqual(boundary_week["billing_year"], 2026)
            self.assertEqual(december_week["lesson_dates"], ["2026-12-12"])
            self.assertEqual(december_week["week_start"], "2026-12-07")
            updated = client.put(
                f"/api/students/{student.id}/payments/2026/December/1",
                json={"paid": False, "amount": 22},
            )
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["lesson_dates"], ["2026-12-12"])
            self.assertFalse(updated.json()["paid"])

    def test_january_lesson_keeps_december_payment_key_and_paid_record(self):
        student = students.create_student(StudentCreate(name="Year boundary", rate=22))
        lessons.create_lesson(student.id, LessonCreate(date=date(2027, 1, 2), taught="Scales"))
        original = payments.upsert_payment(
            student.id, 2026, "December", 4,
            PaymentUpdate(paid=True, amount=22, paid_date=date(2027, 1, 3), notes="Already paid"),
        )
        january = payments.list_payments(student.id, 2027).months[0]
        self.assertEqual(len(january.weeks), 1)
        row = january.weeks[0]
        self.assertEqual(row.id, original.id)
        self.assertEqual(row.billing_year, 2026)
        self.assertEqual(row.billing_month, "December")
        self.assertTrue(row.paid)
        self.assertEqual(row.amount, 22)
        self.assertEqual(row.notes, "Already paid")
        self.assertEqual(january.paid_due_count, int(row.due))
        self.assertFalse(any(month.weeks for month in payments.list_payments(student.id, 2026).months))
        updated = payments.upsert_payment(
            student.id, row.billing_year, row.billing_month, row.week,
            PaymentUpdate(paid=False, amount=22, notes="Updated through display row"),
        )
        self.assertEqual(updated.id, original.id)
        self.assertFalse(updated.paid)
        with database.get_connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM payments WHERE student_id = ?", (student.id,)).fetchone()[0], 1)

    def test_two_lessons_across_month_boundary_do_not_duplicate_weekly_tuition(self):
        student = students.create_student(StudentCreate(name="Two lessons", rate=15))
        for day in (date(2026, 11, 30), date(2026, 12, 1)):
            lessons.create_lesson(student.id, LessonCreate(date=day, taught="Scales"))
        dashboard = payments.list_payments(student.id, 2026)
        weeks = [week for month in dashboard.months for week in month.weeks]
        self.assertEqual(len(weeks), 1)
        self.assertEqual(weeks[0].lesson_dates, [date(2026, 11, 30), date(2026, 12, 1)])
        self.assertEqual(len(dashboard.months[10].weeks), 1)
        self.assertEqual(dashboard.months[11].weeks, [])

    def test_matching_completed_lesson_copies_and_consumes_plan(self):
        lesson_date = date(2026, 7, 20)
        student = students.create_student(StudentCreate(name="Plan Consumer"))
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(
                scheduled_date=lesson_date,
                taught="Planned scales",
                homework="Planned practice",
                notes="Planned notes",
            ),
        )

        completed = lessons.create_lesson(student.id, LessonCreate(date=lesson_date))

        self.assertEqual(completed.taught, "Planned scales")
        self.assertEqual(completed.homework, "Planned practice")
        self.assertEqual(completed.notes, "Planned notes")
        self.assertIsNone(lesson_plans.get_lesson_plan(student.id))

    def test_completed_lesson_date_can_be_edited(self):
        original_date = date(2026, 7, 29)
        corrected_date = date(2026, 7, 27)
        student = students.create_student(StudentCreate(name="Date Correction"))
        completed = lessons.create_lesson(
            student.id,
            LessonCreate(date=original_date, taught="Scales"),
        )

        updated = lessons.update_lesson(
            completed.id,
            LessonUpdate(date=corrected_date),
        )

        self.assertEqual(updated.date, corrected_date)
        self.assertEqual(updated.taught, "Scales")

    def test_edit_onto_plan_date_merges_details_and_consumes_plan(self):
        original_date = date(2026, 7, 20)
        scheduled_date = date(2026, 7, 27)
        student = students.create_student(StudentCreate(name="Edited Plan Consumer"))
        completed = lessons.create_lesson(
            student.id,
            LessonCreate(
                date=original_date,
                taught="Existing scales",
                homework="",
                notes="Existing note",
            ),
        )
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(
                scheduled_date=scheduled_date,
                taught="Planned teaching",
                homework="Planned homework",
                notes="Planned note",
            ),
        )

        updated = lessons.update_lesson(
            completed.id,
            LessonUpdate(date=scheduled_date, notes=None),
        )

        self.assertEqual(updated.date, scheduled_date)
        self.assertEqual(updated.taught, "Existing scales")
        self.assertEqual(updated.homework, "Planned homework")
        self.assertIsNone(updated.notes)
        self.assertIsNone(lesson_plans.get_lesson_plan(student.id))

    def test_edit_to_nonmatching_date_preserves_active_plan(self):
        student = students.create_student(StudentCreate(name="Edited Backfill"))
        completed = lessons.create_lesson(
            student.id,
            LessonCreate(date=date(2026, 7, 20), taught="Historical lesson"),
        )
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(
                scheduled_date=date(2026, 8, 3),
                taught="Future plan",
            ),
        )

        lessons.update_lesson(completed.id, LessonUpdate(date=date(2026, 7, 21)))

        plan = lesson_plans.get_lesson_plan(student.id)
        self.assertEqual(plan.scheduled_date, date(2026, 8, 3))
        self.assertEqual(plan.taught, "Future plan")

    def test_http_lesson_update_accepts_date_and_rejects_null_date(self):
        student = students.create_student(StudentCreate(name="HTTP Date Validation"))
        completed = lessons.create_lesson(
            student.id,
            LessonCreate(date=date(2026, 7, 20), taught="Scales"),
        )

        with TestClient(app) as client:
            valid = client.put(
                f"/api/lessons/{completed.id}",
                json={"date": "2026-07-21"},
            )
            invalid = client.put(
                f"/api/lessons/{completed.id}",
                json={"date": None},
            )

        self.assertEqual(valid.status_code, 200)
        self.assertEqual(valid.json()["date"], "2026-07-21")
        self.assertEqual(invalid.status_code, 422)
        self.assertIn("date cannot be null", str(invalid.json()["detail"]))

    def test_payment_only_week_remains_after_plan_is_unscheduled(self):
        today = database.studio_today()
        student = students.create_student(StudentCreate(name="Legacy Payment Week"))
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(scheduled_date=today),
        )
        week_start = today - timedelta(days=today.weekday())
        dashboard = payments.list_payments(student.id, week_start.year)
        evidence_week = next(
            week
            for month in dashboard.months
            for week in month.weeks
            if week.week_start == week_start
        )
        month = database.MONTHS[week_start.month - 1]
        payments.upsert_payment(
            student.id,
            week_start.year,
            month,
            evidence_week.week,
            PaymentUpdate(paid=False),
        )
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(scheduled_date=None),
        )

        payment_only = payments.list_payments(student.id, week_start.year)
        weeks = [week for month in payment_only.months for week in month.weeks]

        self.assertEqual(len(weeks), 1)
        self.assertIsNotNone(weeks[0].id)
        self.assertEqual(weeks[0].week_start, week_start)

    def test_student_response_keeps_past_explicit_date_and_flags_it_overdue(self):
        yesterday = database.studio_today() - timedelta(days=1)
        student = students.create_student(StudentCreate(name="Overdue Schedule"))
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(scheduled_date=yesterday, taught="Unresolved plan"),
        )

        profile = students.get_student(student.id)
        self.assertEqual(profile.next_lesson_date, yesterday)
        self.assertTrue(profile.next_lesson_overdue)

        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(scheduled_date=None),
        )
        unscheduled = students.get_student(student.id)
        self.assertIsNone(unscheduled.next_lesson_date)
        self.assertFalse(unscheduled.next_lesson_overdue)

    def test_payment_becomes_overdue_when_completed_lesson_date_arrives(self):
        today = database.studio_today()
        yesterday = today - timedelta(days=1)
        planned = students.create_student(StudentCreate(name="Plan Only"))
        completed = students.create_student(StudentCreate(name="Completed Lesson"))
        same_day = students.create_student(StudentCreate(name="Today Lesson"))

        lesson_plans.upsert_lesson_plan(
            planned.id,
            LessonPlanUpdate(scheduled_date=yesterday, taught="Uncompleted plan"),
        )
        lessons.create_lesson(
            completed.id,
            LessonCreate(date=yesterday, taught="Completed yesterday"),
        )
        lessons.create_lesson(
            same_day.id,
            LessonCreate(date=today, taught="Completed today"),
        )

        planned_profile = students.get_student(planned.id)
        self.assertTrue(planned_profile.next_lesson_overdue)
        self.assertFalse(planned_profile.has_overdue_payments)
        self.assertTrue(students.get_student(completed.id).has_overdue_payments)
        self.assertTrue(students.get_student(same_day.id).has_overdue_payments)

    def test_backfilled_completed_lesson_preserves_future_plan(self):
        student = students.create_student(StudentCreate(name="Backfill Test"))
        lesson_plans.upsert_lesson_plan(
            student.id,
            LessonPlanUpdate(scheduled_date=date(2026, 8, 3), taught="Future plan"),
        )

        lessons.create_lesson(
            student.id,
            LessonCreate(date=date(2026, 7, 20), taught="Historical lesson"),
        )

        plan = lesson_plans.get_lesson_plan(student.id)
        self.assertEqual(plan.scheduled_date, date(2026, 8, 3))

    def test_explicit_null_clears_student_fields(self):
        student = students.create_student(
            StudentCreate(name="Clear Test", age=12, parent_name="Parent")
        )
        updated = students.update_student(
            student.id, StudentUpdate(age=None, parent_name=None)
        )
        self.assertIsNone(updated.age)
        self.assertIsNone(updated.parent_name)


if __name__ == "__main__":
    unittest.main()
