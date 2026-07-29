import asyncio
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import database
from routers import students
from schemas import StudentCreate


class MCPServerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        self.db_path = Path(self.temp_dir.name) / "studio.db"
        database.DB_PATH = self.db_path
        database.init_db()
        self.completed_date = database.studio_today() - timedelta(days=1)
        self.next_date = database.studio_today() + timedelta(days=7)
        students.create_student(
            StudentCreate(
                name="Protocol Test Student",
                first_lesson_date=date(2026, 7, 20),
                rate=50,
                lesson_length=45,
            )
        )

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_stdio_handshake_tool_discovery_and_write(self):
        asyncio.run(self._exercise_stdio_server())

        with database.get_connection() as conn:
            lesson = conn.execute("SELECT * FROM lessons").fetchone()
            plan = conn.execute("SELECT * FROM lesson_plans").fetchone()
        self.assertEqual(lesson["taught"], "C-major scale")
        self.assertEqual(plan["scheduled_date"], self.next_date.isoformat())

    async def _exercise_stdio_server(self):
        backend_dir = Path(__file__).resolve().parents[1]
        server = StdioServerParameters(
            command=sys.executable,
            args=[str(backend_dir / "mcp_server.py"), "--transport", "stdio"],
            cwd=backend_dir,
            env={
                "PIANO_STUDIO_DB_PATH": str(self.db_path),
                "STUDIO_TIMEZONE": "America/New_York",
            },
        )

        async with stdio_client(server) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = await session.list_tools()
                self.assertEqual(
                    {tool.name for tool in tools.tools},
                    {
                        "search_students",
                        "get_student",
                        "update_student",
                        "get_lessons_for_date_range",
                        "record_completed_lesson",
                        "get_lesson_plan",
                        "update_lesson_plan",
                        "get_payment_status",
                        "mark_payment",
                        "record_lesson_and_plan_next",
                        "list_lessons_this_week",
                        "list_unpaid_students_this_week",
                        "list_student_materials",
                        "add_student_material",
                        "update_student_material",
                        "archive_student",
                        "restore_student",
                        "get_student_status_history",
                    },
                )
                required_fields = {
                    "search_students": set(),
                    "get_student": {"student_id"},
                    "update_student": {"student_id"},
                    "get_lessons_for_date_range": {"start_date", "end_date"},
                    "record_completed_lesson": {"student_id"},
                    "get_lesson_plan": {"student_id"},
                    "update_lesson_plan": {"student_id"},
                    "get_payment_status": set(),
                    "mark_payment": {"student_id"},
                    "record_lesson_and_plan_next": {
                        "student_name",
                        "next_lesson_date",
                    },
                    "list_lessons_this_week": set(),
                    "list_unpaid_students_this_week": set(),
                    "list_student_materials": {"student_id"},
                    "add_student_material": {"student_id", "title", "item_type"},
                    "update_student_material": {"student_id", "material_id"},
                    "archive_student": {"student_id"},
                    "restore_student": {"student_id"},
                    "get_student_status_history": {"student_id"},
                }
                for tool in tools.tools:
                    self.assertEqual(
                        set(tool.inputSchema.get("required", [])),
                        required_fields[tool.name],
                        tool.name,
                    )
                record_tool = next(
                    tool
                    for tool in tools.tools
                    if tool.name == "record_lesson_and_plan_next"
                )
                self.assertEqual(
                    set(record_tool.inputSchema["required"]),
                    {"student_name", "next_lesson_date"},
                )

                search = await session.call_tool(
                    "search_students", {"query": "Protocol Test", "limit": 5}
                )
                self.assertFalse(search.isError)
                search_payload = json.loads(search.content[0].text)
                self.assertEqual(search_payload["status"], "success")
                self.assertEqual(search_payload["count"], 1)
                student_id = search_payload["students"][0]["id"]

                material = await session.call_tool(
                    "add_student_material",
                    {
                        "student_id": student_id,
                        "title": "Protocol Sonatina",
                        "item_type": "piece",
                        "started_date": "2026-07-01",
                    },
                )
                self.assertFalse(material.isError)
                material_payload = json.loads(material.content[0].text)
                material_id = material_payload["material"]["id"]

                material_update = await session.call_tool(
                    "update_student_material",
                    {
                        "student_id": student_id,
                        "material_id": material_id,
                        "status": "completed",
                        "ended_date": "2026-07-15",
                    },
                )
                self.assertFalse(material_update.isError)
                materials = await session.call_tool(
                    "list_student_materials",
                    {"student_id": student_id, "status_filter": "completed"},
                )
                materials_payload = json.loads(materials.content[0].text)
                self.assertEqual(materials_payload["count"], 1)

                profile = await session.call_tool(
                    "get_student", {"student_id": student_id}
                )
                self.assertFalse(profile.isError)
                profile_payload = json.loads(profile.content[0].text)
                self.assertEqual(
                    profile_payload["student"]["name"], "Protocol Test Student"
                )
                self.assertIsNone(profile_payload["student"]["next_lesson_date"])

                scheduled = await session.call_tool(
                    "update_lesson_plan",
                    {
                        "student_id": student_id,
                        "scheduled_date": self.completed_date.isoformat(),
                        "taught": "C-major scale",
                    },
                )
                self.assertFalse(scheduled.isError)

                scheduled_profile = await session.call_tool(
                    "get_student", {"student_id": student_id}
                )
                scheduled_payload = json.loads(scheduled_profile.content[0].text)
                self.assertEqual(
                    scheduled_payload["student"]["next_lesson_date"],
                    self.completed_date.isoformat(),
                )
                self.assertTrue(
                    scheduled_payload["student"]["next_lesson_overdue"]
                )

                weekly = await session.call_tool(
                    "list_lessons_this_week",
                    {"reference_date": self.completed_date.isoformat()},
                )
                self.assertFalse(weekly.isError)
                self.assertIn("Protocol Test Student", weekly.content[0].text)

                recorded = await session.call_tool(
                    "record_lesson_and_plan_next",
                    {
                        "student_name": "Protocol Test Student",
                        "lesson_date": self.completed_date.isoformat(),
                        "taught": "C-major scale",
                        "homework_assigned": "Practice hands separately",
                        "next_lesson_date": self.next_date.isoformat(),
                        "planned_teaching": "Hands together",
                    },
                )
                self.assertFalse(recorded.isError)
                self.assertIn('"status": "success"', recorded.content[0].text)

                archived = await session.call_tool(
                    "archive_student",
                    {"student_id": student_id, "reason": "Summer pause"},
                )
                archived_payload = json.loads(archived.content[0].text)
                self.assertEqual(archived_payload["status"], "success")
                self.assertTrue(archived_payload["student"]["is_archived"])

                active_search = await session.call_tool(
                    "search_students", {"query": "Protocol Test"}
                )
                self.assertEqual(json.loads(active_search.content[0].text)["count"], 0)
                archived_search = await session.call_tool(
                    "search_students",
                    {"query": "Protocol Test", "status_filter": "archived"},
                )
                self.assertEqual(json.loads(archived_search.content[0].text)["count"], 1)

                blocked_write = await session.call_tool(
                    "update_lesson_plan",
                    {"student_id": student_id, "taught": "Should not change"},
                )
                self.assertEqual(
                    json.loads(blocked_write.content[0].text)["status"], "conflict"
                )
                history = await session.call_tool(
                    "get_student_status_history", {"student_id": student_id}
                )
                self.assertEqual(json.loads(history.content[0].text)["count"], 1)
                restored = await session.call_tool(
                    "restore_student", {"student_id": student_id}
                )
                self.assertEqual(
                    json.loads(restored.content[0].text)["status"], "success"
                )


if __name__ == "__main__":
    unittest.main()
