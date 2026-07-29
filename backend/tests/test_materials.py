import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import database
from main import app


class StudentMaterialsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "studio.db"
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def create_student(self, client, name="Material Test Student"):
        response = client.post("/api/students", json={"name": name})
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def test_crud_supports_types_statuses_optional_dates_and_duplicate_titles(self):
        with TestClient(app) as client:
            student_id = self.create_student(client)
            current = client.post(
                f"/api/students/{student_id}/materials",
                json={
                    "title": "Minuet in G",
                    "item_type": "piece",
                    "composer_author": "Petzold",
                    "started_date": "2026-07-01",
                    "status": "in_progress",
                },
            )
            completed = client.post(
                f"/api/students/{student_id}/materials",
                json={
                    "title": "Piano Adventures Level 1",
                    "item_type": "method_book",
                    "status": "completed",
                },
            )
            duplicate = client.post(
                f"/api/students/{student_id}/materials",
                json={
                    "title": "Minuet in G",
                    "item_type": "piece",
                    "status": "dropped",
                    "ended_date": "2025-11-01",
                },
            )

            self.assertEqual(current.status_code, 201)
            self.assertEqual(completed.status_code, 201)
            self.assertIsNone(completed.json()["started_date"])
            self.assertIsNone(completed.json()["ended_date"])
            self.assertEqual(duplicate.status_code, 201)

            material_id = current.json()["id"]
            updated = client.put(
                f"/api/materials/{material_id}",
                json={
                    "status": "completed",
                    "ended_date": "2026-07-20",
                    "composer_author": None,
                },
            )
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["status"], "completed")
            self.assertIsNone(updated.json()["composer_author"])

            listed = client.get(f"/api/students/{student_id}/materials")
            self.assertEqual(listed.status_code, 200)
            self.assertEqual(len(listed.json()), 3)
            self.assertEqual(
                sum(item["title"] == "Minuet in G" for item in listed.json()),
                2,
            )

            deleted = client.delete(f"/api/materials/{duplicate.json()['id']}")
            self.assertEqual(deleted.status_code, 204)
            self.assertEqual(
                len(client.get(f"/api/students/{student_id}/materials").json()),
                2,
            )

    def test_date_validation_partial_clearing_and_not_found_responses(self):
        with TestClient(app) as client:
            student_id = self.create_student(client)
            backwards = client.post(
                f"/api/students/{student_id}/materials",
                json={
                    "title": "Backwards",
                    "item_type": "piece",
                    "status": "completed",
                    "started_date": "2026-07-20",
                    "ended_date": "2026-07-01",
                },
            )
            in_progress_with_end = client.post(
                f"/api/students/{student_id}/materials",
                json={
                    "title": "Contradiction",
                    "item_type": "piece",
                    "status": "in_progress",
                    "ended_date": "2026-07-20",
                },
            )
            self.assertEqual(backwards.status_code, 422)
            self.assertEqual(in_progress_with_end.status_code, 422)

            created = client.post(
                f"/api/students/{student_id}/materials",
                json={
                    "title": "Editable",
                    "item_type": "piece",
                    "status": "completed",
                    "started_date": "2026-07-01",
                    "ended_date": "2026-07-20",
                    "notes": "Original note",
                },
            ).json()
            invalid_update = client.put(
                f"/api/materials/{created['id']}",
                json={"status": "in_progress"},
            )
            corrected = client.put(
                f"/api/materials/{created['id']}",
                json={"status": "in_progress", "ended_date": None, "notes": None},
            )
            self.assertEqual(invalid_update.status_code, 422)
            self.assertEqual(corrected.status_code, 200)
            self.assertIsNone(corrected.json()["ended_date"])
            self.assertIsNone(corrected.json()["notes"])

            self.assertEqual(client.put("/api/materials/missing", json={"notes": "x"}).status_code, 404)
            self.assertEqual(client.delete("/api/materials/missing").status_code, 404)
            self.assertEqual(client.get("/api/students/missing/materials").status_code, 404)

    def test_deleting_student_removes_material_history(self):
        with TestClient(app) as client:
            student_id = self.create_student(client)
            created = client.post(
                f"/api/students/{student_id}/materials",
                json={"title": "Cascade Piece", "item_type": "piece"},
            )
            self.assertEqual(created.status_code, 201)
            self.assertEqual(
                client.post(f"/api/students/{student_id}/archive", json={}).status_code,
                200,
            )
            self.assertEqual(
                client.request(
                    "DELETE",
                    f"/api/students/{student_id}",
                    json={"confirmation_name": "Material Test Student"},
                ).status_code,
                204,
            )

        with database.get_connection() as conn:
            count = conn.execute("SELECT COUNT(*) FROM student_materials").fetchone()[0]
        self.assertEqual(count, 0)


class StudentMaterialsMigrationTests(unittest.TestCase):
    def test_existing_database_receives_material_table_without_losing_students(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "existing.db"
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE students (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
            conn.execute("INSERT INTO students (id, name) VALUES ('existing', 'Existing Student')")
            conn.commit()
            conn.close()

            original_db_path = database.DB_PATH
            try:
                database.DB_PATH = db_path
                database.init_db()
                with database.get_connection() as migrated:
                    table = migrated.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='student_materials'"
                    ).fetchone()
                    student = migrated.execute(
                        "SELECT name FROM students WHERE id='existing'"
                    ).fetchone()
                self.assertIsNotNone(table)
                self.assertEqual(student["name"], "Existing Student")
            finally:
                database.DB_PATH = original_db_path


if __name__ == "__main__":
    unittest.main()
