"""Unit and HTTP integration tests for the Taskflow To-Do application."""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from app import create_server  # noqa: E402
from db import NotFoundError, TodoDatabase, ValidationError  # noqa: E402


class TodoDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_todos.db"
        self.db = TodoDatabase(self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_create_get_update_delete_lifecycle(self) -> None:
        today = date.today().isoformat()
        created = self.db.create_task(
            {
                "title": "Write project proposal",
                "notes": "Include timeline and budget",
                "priority": "high",
                "category": "Work",
                "due_date": today,
                "subtasks": ["Draft outline", {"title": "Add budget", "completed": True}],
            }
        )
        self.assertEqual(created["title"], "Write project proposal")
        self.assertEqual(created["priority"], "high")
        self.assertEqual(created["category"], "Work")
        self.assertFalse(created["completed"])
        self.assertEqual(len(created["subtasks"]), 2)
        self.assertTrue(created["subtasks"][1]["completed"])

        updated = self.db.update_task(created["id"], {"completed": True, "priority": "low"})
        self.assertTrue(updated["completed"])
        self.assertIsNotNone(updated["completed_at"])
        self.assertEqual(updated["priority"], "low")

        reopened = self.db.update_task(created["id"], {"completed": False})
        self.assertFalse(reopened["completed"])
        self.assertIsNone(reopened["completed_at"])

        self.db.delete_task(created["id"])
        with self.assertRaises(NotFoundError):
            self.db.get_task(created["id"])

    def test_filters_sorting_and_stats(self) -> None:
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        today = date.today().isoformat()
        tomorrow = (date.today() + timedelta(days=1)).isoformat()

        t1 = self.db.create_task({"title": "Overdue task", "priority": "low", "category": "Personal", "due_date": yesterday})
        t2 = self.db.create_task({"title": "Today urgent", "priority": "high", "category": "Work", "due_date": today})
        t3 = self.db.create_task({"title": "Tomorrow study", "priority": "medium", "category": "Study", "due_date": tomorrow, "completed": True})

        res = self.db.list_tasks(sort="priority")
        self.assertEqual([t["id"] for t in res["tasks"]], [t2["id"], t1["id"], t3["id"]])
        stats = res["stats"]
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["completed"], 1)
        self.assertEqual(stats["active"], 2)
        self.assertEqual(stats["overdue"], 1)
        self.assertEqual(stats["due_today"], 1)
        self.assertEqual(stats["high_priority"], 1)

        work_only = self.db.list_tasks(category="work")
        self.assertEqual([t["id"] for t in work_only["tasks"]], [t2["id"]])

        search_res = self.db.list_tasks(q="urgent")
        self.assertEqual([t["id"] for t in search_res["tasks"]], [t2["id"]])

        cleared = self.db.clear_completed()
        self.assertEqual(cleared, 1)
        self.assertEqual(self.db.list_tasks()["stats"]["total"], 2)

    def test_reorder_and_subtasks(self) -> None:
        a = self.db.create_task({"title": "Task A"})
        b = self.db.create_task({"title": "Task B"})
        c = self.db.create_task({"title": "Task C"})

        self.db.reorder_tasks([b["id"], c["id"], a["id"]])
        ordered = self.db.list_tasks(sort="position")["tasks"]
        self.assertEqual([t["id"] for t in ordered], [b["id"], c["id"], a["id"]])

        sub = self.db.add_subtask(a["id"], {"title": "First step"})
        self.assertFalse(sub["completed"])
        sub_updated = self.db.update_subtask(sub["id"], {"completed": True, "title": "Step 1"})
        self.assertTrue(sub_updated["completed"])
        self.assertEqual(sub_updated["title"], "Step 1")

        self.db.delete_subtask(sub["id"])
        self.assertEqual(self.db.get_task(a["id"])["subtasks"], [])

    def test_validation_errors(self) -> None:
        with self.assertRaises(ValidationError):
            self.db.create_task({"title": "   "})
        with self.assertRaises(ValidationError):
            self.db.create_task({"title": "Valid", "priority": "urgent"})
        with self.assertRaises(ValidationError):
            self.db.create_task({"title": "Valid", "due_date": "2026-99-99"})


class TodoHTTPTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "http_todos.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def _request(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict | str, str]:
        body_bytes = None
        headers = {}
        if payload is not None:
            body_bytes = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(body_bytes))
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body_bytes, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            ctype = resp.getheader("Content-Type", "")
            body = json.loads(raw) if "application/json" in ctype else raw
            return resp.status, body, ctype
        finally:
            conn.close()

    def test_static_pages_and_health(self) -> None:
        status, html_body, ctype = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("Daybook", html_body)

        status, _, ctype = self._request("GET", "/static/styles.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", ctype)

        status, _, ctype = self._request("GET", "/static/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", ctype)

        status, health, _ = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health, {"status": "ok"})

        status, _, _ = self._request("GET", "/static/../app.py")
        self.assertEqual(status, 403)

    def test_api_crud_and_errors(self) -> None:
        status, created, _ = self._request(
            "POST",
            "/api/tasks",
            {"title": "Ship release", "priority": "high", "category": "Work"},
        )
        self.assertEqual(status, 201)
        task_id = created["task"]["id"]

        status, second, _ = self._request("POST", "/api/tasks", {"title": "Write docs"})
        self.assertEqual(status, 201)
        second_id = second["task"]["id"]

        status, reorder_res, _ = self._request(
            "POST", "/api/tasks/reorder", {"ordered_ids": [task_id, second_id]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(reorder_res["reordered"])

        status, listing, _ = self._request("GET", "/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual([t["id"] for t in listing["tasks"]], [task_id, second_id])

        status, sub_created, _ = self._request(
            "POST",
            f"/api/tasks/{task_id}/subtasks",
            {"title": "Run final checks"},
        )
        self.assertEqual(status, 201)
        sub_id = sub_created["subtask"]["id"]

        status, sub_patched, _ = self._request(
            "PATCH",
            f"/api/subtasks/{sub_id}",
            {"completed": True},
        )
        self.assertEqual(status, 200)
        self.assertTrue(sub_patched["subtask"]["completed"])

        status, patched, _ = self._request(
            "PATCH",
            f"/api/tasks/{task_id}",
            {"completed": True},
        )
        self.assertEqual(status, 200)
        self.assertTrue(patched["task"]["completed"])

        status, cleared, _ = self._request("POST", "/api/tasks/clear-completed")
        self.assertEqual(status, 200)
        self.assertEqual(cleared["deleted"], 1)

        status, deleted, _ = self._request("DELETE", f"/api/tasks/{second_id}")
        self.assertEqual(status, 200)
        self.assertTrue(deleted["deleted"])

        status, err_body, _ = self._request("POST", "/api/tasks", {"title": ""})
        self.assertEqual(status, 400)
        self.assertIn("error", err_body)

        status, not_found, _ = self._request("GET", "/api/tasks/99999")
        self.assertEqual(status, 404)
        self.assertIn("error", not_found)


if __name__ == "__main__":
    unittest.main()
