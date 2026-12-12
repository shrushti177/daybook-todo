"""SQLite persistence layer for the To-Do List web application."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterator

VALID_PRIORITIES = ("low", "medium", "high")
DEFAULT_CATEGORY = "Personal"
MAX_TITLE_LENGTH = 200
MAX_NOTES_LENGTH = 2000
MAX_CATEGORY_LENGTH = 40


class ValidationError(ValueError):
    """Raised when user input fails validation."""


class NotFoundError(LookupError):
    """Raised when a requested task or subtask does not exist."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def validate_title(value: Any, *, field_name: str = "title") -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string.")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(f"{field_name} cannot be empty.")
    if len(cleaned) > MAX_TITLE_LENGTH:
        raise ValidationError(f"{field_name} must be at most {MAX_TITLE_LENGTH} characters.")
    return cleaned


def validate_notes(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError("notes must be a string.")
    cleaned = value.strip()
    if len(cleaned) > MAX_NOTES_LENGTH:
        raise ValidationError(f"notes must be at most {MAX_NOTES_LENGTH} characters.")
    return cleaned


def validate_priority(value: Any) -> str:
    if value is None:
        return "medium"
    if not isinstance(value, str) or value.lower() not in VALID_PRIORITIES:
        raise ValidationError(f"priority must be one of: {', '.join(VALID_PRIORITIES)}.")
    return value.lower()


def validate_category(value: Any) -> str:
    if value is None:
        return DEFAULT_CATEGORY
    if not isinstance(value, str):
        raise ValidationError("category must be a string.")
    cleaned = value.strip()
    if not cleaned:
        return DEFAULT_CATEGORY
    if len(cleaned) > MAX_CATEGORY_LENGTH:
        raise ValidationError(f"category must be at most {MAX_CATEGORY_LENGTH} characters.")
    return cleaned


def validate_due_date(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValidationError("due_date must be a YYYY-MM-DD string or null.")
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError("due_date must be a valid YYYY-MM-DD date.") from exc
    return cleaned


class TodoDatabase:
    """Encapsulates all SQLite queries and schema initialization."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    completed INTEGER NOT NULL DEFAULT 0,
                    priority TEXT NOT NULL DEFAULT 'medium',
                    category TEXT NOT NULL DEFAULT 'Personal',
                    due_date TEXT DEFAULT NULL,
                    position INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT DEFAULT NULL
                );

                CREATE TABLE IF NOT EXISTS subtasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    position INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_tasks_completed ON tasks(completed);
                CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date);
                CREATE INDEX IF NOT EXISTS idx_tasks_position ON tasks(position, id);
                CREATE INDEX IF NOT EXISTS idx_subtasks_task_id ON subtasks(task_id, position, id);
                """
            )

    def _row_to_task(self, row: sqlite3.Row, subtasks: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "notes": row["notes"],
            "completed": bool(row["completed"]),
            "priority": row["priority"],
            "category": row["category"],
            "due_date": row["due_date"],
            "position": row["position"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
            "subtasks": subtasks,
        }

    def _fetch_subtasks_map(self, conn: sqlite3.Connection, task_ids: list[int] | None = None) -> dict[int, list[dict[str, Any]]]:
        result: dict[int, list[dict[str, Any]]] = {}
        if task_ids is not None:
            if not task_ids:
                return result
            placeholders = ",".join("?" for _ in task_ids)
            rows = conn.execute(
                f"SELECT id, task_id, title, completed, position FROM subtasks "
                f"WHERE task_id IN ({placeholders}) ORDER BY position ASC, id ASC",
                task_ids,
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, task_id, title, completed, position FROM subtasks ORDER BY position ASC, id ASC"
            ).fetchall()

        for row in rows:
            result.setdefault(row["task_id"], []).append(
                {
                    "id": row["id"],
                    "task_id": row["task_id"],
                    "title": row["title"],
                    "completed": bool(row["completed"]),
                    "position": row["position"],
                }
            )
        return result

    def get_task(self, task_id: int) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Task {task_id} not found.")
            subtasks_map = self._fetch_subtasks_map(conn, [task_id])
            return self._row_to_task(row, subtasks_map.get(task_id, []))

    def list_tasks(
        self,
        *,
        q: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        sort: str | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            all_rows = conn.execute("SELECT * FROM tasks ORDER BY position ASC, id DESC").fetchall()
            subtasks_map = self._fetch_subtasks_map(conn)

        all_tasks = [self._row_to_task(row, subtasks_map.get(row["id"], [])) for row in all_rows]
        stats = self._compute_stats(all_tasks)

        filtered = all_tasks
        if status == "active":
            filtered = [t for t in filtered if not t["completed"]]
        elif status == "completed":
            filtered = [t for t in filtered if t["completed"]]

        if priority and priority in VALID_PRIORITIES:
            filtered = [t for t in filtered if t["priority"] == priority]

        if category:
            cat_lower = category.strip().lower()
            filtered = [t for t in filtered if t["category"].lower() == cat_lower]

        if q and q.strip():
            needle = q.strip().lower()
            filtered = [
                t
                for t in filtered
                if needle in t["title"].lower()
                or needle in t["notes"].lower()
                or needle in t["category"].lower()
                or any(needle in s["title"].lower() for s in t["subtasks"])
            ]

        filtered = self._sort_tasks(filtered, sort or "position")
        return {"tasks": filtered, "stats": stats}

    def _compute_stats(self, tasks: list[dict[str, Any]]) -> dict[str, Any]:
        today_str = date.today().isoformat()
        total = len(tasks)
        completed = sum(1 for t in tasks if t["completed"])
        active = total - completed
        overdue = sum(
            1
            for t in tasks
            if not t["completed"] and t["due_date"] is not None and t["due_date"] < today_str
        )
        due_today = sum(
            1
            for t in tasks
            if not t["completed"] and t["due_date"] == today_str
        )
        upcoming = sum(
            1
            for t in tasks
            if not t["completed"] and t["due_date"] is not None and t["due_date"] > today_str
        )
        high_priority = sum(
            1 for t in tasks if not t["completed"] and t["priority"] == "high"
        )

        categories: dict[str, dict[str, int]] = {}
        for t in tasks:
            cat = t["category"]
            entry = categories.setdefault(cat, {"total": 0, "active": 0, "completed": 0})
            entry["total"] += 1
            if t["completed"]:
                entry["completed"] += 1
            else:
                entry["active"] += 1

        return {
            "total": total,
            "completed": completed,
            "active": active,
            "overdue": overdue,
            "due_today": due_today,
            "upcoming": upcoming,
            "high_priority": high_priority,
            "completion_rate": round((completed / total) * 100) if total else 0,
            "categories": categories,
        }

    def _sort_tasks(self, tasks: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
        priority_rank = {"high": 0, "medium": 1, "low": 2}
        if sort == "due_date":
            return sorted(
                tasks,
                key=lambda t: (
                    t["completed"],
                    t["due_date"] is None,
                    t["due_date"] or "9999-12-31",
                    priority_rank.get(t["priority"], 1),
                    t["position"],
                ),
            )
        if sort == "priority":
            return sorted(
                tasks,
                key=lambda t: (
                    t["completed"],
                    priority_rank.get(t["priority"], 1),
                    t["due_date"] is None,
                    t["due_date"] or "9999-12-31",
                    t["position"],
                ),
            )
        if sort == "created_at":
            return sorted(tasks, key=lambda t: (t["completed"], t["created_at"]), reverse=False)
        if sort == "newest":
            return sorted(tasks, key=lambda t: t["id"], reverse=True)
        if sort == "title":
            return sorted(tasks, key=lambda t: (t["completed"], t["title"].lower()))
        # Default: manual position order, with active tasks before completed when in mixed views
        return sorted(tasks, key=lambda t: (t["position"], -t["id"]))

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")

        title = validate_title(payload.get("title"))
        notes = validate_notes(payload.get("notes"))
        priority = validate_priority(payload.get("priority"))
        category = validate_category(payload.get("category"))
        due_date = validate_due_date(payload.get("due_date"))
        completed = bool(payload.get("completed", False))

        raw_subtasks = payload.get("subtasks") or []
        if not isinstance(raw_subtasks, list):
            raise ValidationError("subtasks must be an array.")

        parsed_subtasks: list[tuple[str, bool]] = []
        for item in raw_subtasks:
            if isinstance(item, str):
                sub_title = validate_title(item, field_name="subtask title")
                parsed_subtasks.append((sub_title, False))
            elif isinstance(item, dict):
                sub_title = validate_title(item.get("title"), field_name="subtask title")
                parsed_subtasks.append((sub_title, bool(item.get("completed", False))))
            else:
                raise ValidationError("Each subtask must be a string or object with title.")

        now = _utc_now_iso()
        completed_at = now if completed else None

        with self._connect() as conn:
            min_pos_row = conn.execute("SELECT MIN(position) AS min_pos FROM tasks").fetchone()
            min_pos = min_pos_row["min_pos"] if min_pos_row and min_pos_row["min_pos"] is not None else 1
            position = min_pos - 1

            cursor = conn.execute(
                """
                INSERT INTO tasks (title, notes, completed, priority, category, due_date, position, created_at, updated_at, completed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, notes, int(completed), priority, category, due_date, position, now, now, completed_at),
            )
            task_id = int(cursor.lastrowid)

            for idx, (sub_title, sub_completed) in enumerate(parsed_subtasks):
                conn.execute(
                    "INSERT INTO subtasks (task_id, title, completed, position) VALUES (?, ?, ?, ?)",
                    (task_id, sub_title, int(sub_completed), idx),
                )

        return self.get_task(task_id)

    def update_task(self, task_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")

        existing = self.get_task(task_id)
        fields: dict[str, Any] = {}

        if "title" in payload:
            fields["title"] = validate_title(payload["title"])
        if "notes" in payload:
            fields["notes"] = validate_notes(payload["notes"])
        if "priority" in payload:
            fields["priority"] = validate_priority(payload["priority"])
        if "category" in payload:
            fields["category"] = validate_category(payload["category"])
        if "due_date" in payload:
            fields["due_date"] = validate_due_date(payload["due_date"])
        if "position" in payload:
            pos = payload["position"]
            if not isinstance(pos, int) or isinstance(pos, bool):
                raise ValidationError("position must be an integer.")
            fields["position"] = pos

        now = _utc_now_iso()
        if "completed" in payload:
            completed = bool(payload["completed"])
            fields["completed"] = int(completed)
            if completed and not existing["completed"]:
                fields["completed_at"] = now
            elif not completed:
                fields["completed_at"] = None

        if not fields:
            return existing

        fields["updated_at"] = now
        assignments = ", ".join(f"{col} = ?" for col in fields)
        values = list(fields.values()) + [task_id]

        with self._connect() as conn:
            conn.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", values)

        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> None:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            if cursor.rowcount == 0:
                raise NotFoundError(f"Task {task_id} not found.")

    def clear_completed(self) -> int:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM tasks WHERE completed = 1")
            return cursor.rowcount

    def reorder_tasks(self, ordered_ids: list[int]) -> None:
        if not isinstance(ordered_ids, list) or not all(
            isinstance(item, int) and not isinstance(item, bool) for item in ordered_ids
        ):
            raise ValidationError("ordered_ids must be an array of task IDs.")

        with self._connect() as conn:
            for index, task_id in enumerate(ordered_ids):
                conn.execute("UPDATE tasks SET position = ? WHERE id = ?", (index, task_id))

    def add_subtask(self, task_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")
        self.get_task(task_id)
        title = validate_title(payload.get("title"), field_name="subtask title")
        completed = int(bool(payload.get("completed", False)))

        with self._connect() as conn:
            max_pos_row = conn.execute(
                "SELECT COALESCE(MAX(position), -1) AS max_pos FROM subtasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            position = int(max_pos_row["max_pos"]) + 1
            cursor = conn.execute(
                "INSERT INTO subtasks (task_id, title, completed, position) VALUES (?, ?, ?, ?)",
                (task_id, title, completed, position),
            )
            conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (_utc_now_iso(), task_id))
            subtask_id = int(cursor.lastrowid)
            row = conn.execute("SELECT * FROM subtasks WHERE id = ?", (subtask_id,)).fetchone()
            return {
                "id": row["id"],
                "task_id": row["task_id"],
                "title": row["title"],
                "completed": bool(row["completed"]),
                "position": row["position"],
            }

    def update_subtask(self, subtask_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")

        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM subtasks WHERE id = ?", (subtask_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Subtask {subtask_id} not found.")

            fields: dict[str, Any] = {}
            if "title" in payload:
                fields["title"] = validate_title(payload["title"], field_name="subtask title")
            if "completed" in payload:
                fields["completed"] = int(bool(payload["completed"]))

            if fields:
                assignments = ", ".join(f"{col} = ?" for col in fields)
                conn.execute(
                    f"UPDATE subtasks SET {assignments} WHERE id = ?",
                    list(fields.values()) + [subtask_id],
                )
                conn.execute(
                    "UPDATE tasks SET updated_at = ? WHERE id = ?",
                    (_utc_now_iso(), existing["task_id"]),
                )

            row = conn.execute("SELECT * FROM subtasks WHERE id = ?", (subtask_id,)).fetchone()
            return {
                "id": row["id"],
                "task_id": row["task_id"],
                "title": row["title"],
                "completed": bool(row["completed"]),
                "position": row["position"],
            }

    def delete_subtask(self, subtask_id: int) -> None:
        with self._connect() as conn:
            existing = conn.execute("SELECT task_id FROM subtasks WHERE id = ?", (subtask_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Subtask {subtask_id} not found.")
            conn.execute("DELETE FROM subtasks WHERE id = ?", (subtask_id,))
            conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (_utc_now_iso(), existing["task_id"]))
