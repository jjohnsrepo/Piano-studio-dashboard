import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import database
from main import app


class StudentArchivingTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "studio.db"
        database.init_db()
        self.client = TestClient(app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def create_student(self, name="Lifecycle Student", **extra):
        response = self.client.post("/api/students", json={"name": name, **extra})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def test_archive_restore_history_filters_and_repeated_conflicts(self):
        student = self.create_student()
        student_id = student["id"]

        archived = self.client.post(
            f"/api/students/{student_id}/archive",
            json={"reason": "Taking a semester off"},
        )
        self.assertEqual(archived.status_code, 200)
        self.assertTrue(archived.json()["is_archived"])
        self.assertIsNotNone(archived.json()["archived_at"])
        datetime.fromisoformat(archived.json()["archived_at"])
        self.assertEqual(
            self.client.post(f"/api/students/{student_id}/archive", json={}).status_code,
            409,
        )
        self.assertEqual(self.client.get("/api/students").json(), [])
        self.assertEqual(
            [row["id"] for row in self.client.get("/api/students?status=archived").json()],
            [student_id],
        )
        self.assertEqual(
            [row["id"] for row in self.client.get("/api/students?status=all").json()],
            [student_id],
        )

        history = self.client.get(f"/api/students/{student_id}/status-history").json()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["event_type"], "archived")
        self.assertEqual(history[0]["source"], "web")
        self.assertEqual(history[0]["reason"], "Taking a semester off")

        restored = self.client.post(
            f"/api/students/{student_id}/restore", json={"reason": "Returning"}
        )
        self.assertEqual(restored.status_code, 200)
        self.assertFalse(restored.json()["is_archived"])
        self.assertIsNone(restored.json()["archived_at"])
        self.assertEqual(
            self.client.post(f"/api/students/{student_id}/restore", json={}).status_code,
            409,
        )
        history = self.client.get(f"/api/students/{student_id}/status-history").json()
        self.assertEqual([event["event_type"] for event in history], ["restored", "archived"])

    def test_archive_preserves_records_suspends_plan_and_blocks_mutations(self):
        today = database.studio_today()
        student = self.create_student(
            rate=60,
            out_of_teaching_range=True,
            travel_fee_amount=20,
        )
        student_id = student["id"]
        lesson = self.client.post(
            f"/api/students/{student_id}/lessons",
            json={"date": (today - timedelta(days=7)).isoformat(), "taught": "Scales"},
        ).json()
        note = self.client.post(
            f"/api/students/{student_id}/notes",
            json={"date": today.isoformat(), "note": "Keep this"},
        ).json()
        material = self.client.post(
            f"/api/students/{student_id}/materials",
            json={"title": "Sonatina", "item_type": "piece"},
        ).json()
        scheduled = today + timedelta(days=2)
        self.client.put(
            f"/api/students/{student_id}/lesson-plan",
            json={"scheduled_date": scheduled.isoformat(), "taught": "Arpeggios"},
        )
        schedule_week_start = scheduled - timedelta(days=scheduled.weekday())
        schedule_month = database.MONTHS[schedule_week_start.month - 1]
        schedule_week = next(
            item
            for item in database.weeks_for_month(schedule_week_start.year, schedule_month)
            if item["week_start"] == schedule_week_start.isoformat()
        )["week"]

        self.assertEqual(
            self.client.post(f"/api/students/{student_id}/archive", json={}).status_code,
            200,
        )
        direct = self.client.get(f"/api/students/{student_id}").json()
        self.assertEqual(direct["next_lesson_date"], scheduled.isoformat())
        self.assertEqual(len(self.client.get(f"/api/students/{student_id}/lessons").json()), 1)
        self.assertEqual(len(self.client.get(f"/api/students/{student_id}/notes").json()), 1)
        self.assertEqual(len(self.client.get(f"/api/students/{student_id}/materials").json()), 1)
        self.assertIsNotNone(self.client.get(f"/api/students/{student_id}/lesson-plan").json())

        blocked = [
            self.client.put(f"/api/students/{student_id}", json={"age": 12}),
            self.client.post(f"/api/students/{student_id}/lessons", json={"date": today.isoformat()}),
            self.client.put(f"/api/lessons/{lesson['id']}", json={"notes": "blocked"}),
            self.client.delete(f"/api/lessons/{lesson['id']}"),
            self.client.put(f"/api/students/{student_id}/lesson-plan", json={"taught": "blocked"}),
            self.client.delete(f"/api/students/{student_id}/lesson-plan"),
            self.client.post(f"/api/students/{student_id}/notes", json={"date": today.isoformat(), "note": "blocked"}),
            self.client.put(f"/api/notes/{note['id']}", json={"note": "blocked"}),
            self.client.delete(f"/api/notes/{note['id']}"),
            self.client.post(f"/api/students/{student_id}/materials", json={"title": "blocked", "item_type": "piece"}),
            self.client.put(f"/api/materials/{material['id']}", json={"notes": "blocked"}),
            self.client.delete(f"/api/materials/{material['id']}"),
            self.client.put(
                f"/api/students/{student_id}/payments/{schedule_week_start.year}/{schedule_month}/{schedule_week}",
                json={"paid": True},
            ),
            self.client.put(
                f"/api/students/{student_id}/travel-fees/{schedule_week_start.year}/{schedule_month}",
                json={"paid": True},
            ),
        ]
        self.assertTrue(all(response.status_code == 409 for response in blocked))

        week_start = scheduled - timedelta(days=scheduled.weekday())
        year = week_start.year
        dashboard = self.client.get(
            f"/api/students/{student_id}/payments?year={year}"
        ).json()
        visible_week_starts = {
            week["week_start"] for month in dashboard["months"] for week in month["weeks"]
        }
        self.assertNotIn(week_start.isoformat(), visible_week_starts)

        self.client.post(f"/api/students/{student_id}/restore", json={})
        restored = self.client.get(f"/api/students/{student_id}").json()
        self.assertEqual(restored["next_lesson_date"], scheduled.isoformat())
        dashboard = self.client.get(
            f"/api/students/{student_id}/payments?year={year}"
        ).json()
        visible_week_starts = {
            week["week_start"] for month in dashboard["months"] for week in month["weeks"]
        }
        self.assertIn(week_start.isoformat(), visible_week_starts)

    def test_permanent_delete_requires_archival_and_exact_name_then_erases_all(self):
        student = self.create_student(name="Exact Case")
        student_id = student["id"]
        active_delete = self.client.request(
            "DELETE",
            f"/api/students/{student_id}",
            json={"confirmation_name": "Exact Case"},
        )
        self.assertEqual(active_delete.status_code, 409)
        self.client.post(f"/api/students/{student_id}/archive", json={})
        wrong = self.client.request(
            "DELETE",
            f"/api/students/{student_id}",
            json={"confirmation_name": "exact case"},
        )
        self.assertEqual(wrong.status_code, 422)
        deleted = self.client.request(
            "DELETE",
            f"/api/students/{student_id}",
            json={"confirmation_name": "Exact Case"},
        )
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.get(f"/api/students/{student_id}").status_code, 404)
        with database.get_connection() as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM student_status_events WHERE student_id = ?",
                    (student_id,),
                ).fetchone()[0],
                0,
            )


class StudentArchiveMigrationTests(unittest.TestCase):
    def test_existing_students_migrate_as_active(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "legacy.db"
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE students (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
            conn.execute("INSERT INTO students VALUES ('legacy', 'Legacy Student')")
            conn.commit()
            conn.close()
            original = database.DB_PATH
            try:
                database.DB_PATH = path
                database.init_db()
                with database.get_connection() as migrated:
                    student = migrated.execute(
                        "SELECT archived_at FROM students WHERE id = 'legacy'"
                    ).fetchone()
                    events_table = migrated.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='student_status_events'"
                    ).fetchone()
                self.assertIsNone(student["archived_at"])
                self.assertIsNotNone(events_table)
            finally:
                database.DB_PATH = original


if __name__ == "__main__":
    unittest.main()
