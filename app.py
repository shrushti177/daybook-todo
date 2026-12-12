"""HTTP server and REST API for the To-Do List web application."""

from __future__ import annotations

import argparse
import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from db import NotFoundError, TodoDatabase, ValidationError

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DB_PATH = BASE_DIR / "data" / "todos.db"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

MAX_JSON_BODY_BYTES = 256 * 1024  # 256 KB

TASK_DETAIL_RE = re.compile(r"^/api/tasks/(\d+)$")
TASK_SUBTASKS_RE = re.compile(r"^/api/tasks/(\d+)/subtasks$")
SUBTASK_DETAIL_RE = re.compile(r"^/api/subtasks/(\d+)$")


class TodoHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying the TodoDatabase instance."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],
        db: TodoDatabase,
        static_dir: Path = STATIC_DIR,
    ) -> None:
        self.db = db
        self.static_dir = static_dir.resolve()
        super().__init__(server_address, RequestHandlerClass)


class TodoRequestHandler(BaseHTTPRequestHandler):
    """Handles static UI assets and JSON REST API requests."""

    server: TodoHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep server output concise and readable.
        super().log_message(format, *args)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json_body(self) -> Any:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise ValidationError("Missing Content-Length header.")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.") from exc
        if length < 0 or length > MAX_JSON_BODY_BYTES:
            raise ValidationError("Request payload is too large.")
        if length == 0:
            raise ValidationError("Request body cannot be empty.")

        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Invalid JSON request body.") from exc

    def _serve_static(self, rel_path: str) -> None:
        cleaned = rel_path.lstrip("/")
        if not cleaned:
            cleaned = "index.html"
        target = (self.server.static_dir / cleaned).resolve()
        try:
            target.relative_to(self.server.static_dir)
        except ValueError:
            self._send_error_json(HTTPStatus.FORBIDDEN, "Forbidden.")
            return

        if not target.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, "File not found.")
            return

        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _handle_exception(self, exc: Exception) -> None:
        if isinstance(exc, ValidationError):
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        elif isinstance(exc, NotFoundError):
            self._send_error_json(HTTPStatus.NOT_FOUND, str(exc))
        else:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, "Internal server error.")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            if path == "/" or path == "/index.html":
                self._serve_static("index.html")
                return
            if path.startswith("/static/"):
                self._serve_static(path[len("/static/") :])
                return
            if path == "/api/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
                return
            if path == "/api/tasks":
                qs = parse_qs(parsed.query)
                result = self.server.db.list_tasks(
                    q=qs.get("q", [None])[0],
                    status=qs.get("status", [None])[0],
                    priority=qs.get("priority", [None])[0],
                    category=qs.get("category", [None])[0],
                    sort=qs.get("sort", [None])[0],
                )
                self._send_json(HTTPStatus.OK, result)
                return

            match = TASK_DETAIL_RE.match(path)
            if match:
                task_id = int(match.group(1))
                self._send_json(HTTPStatus.OK, {"task": self.server.db.get_task(task_id)})
                return

            self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")
        except Exception as exc:  # noqa: BLE001
            self._handle_exception(exc)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path

        try:
            if path == "/api/tasks":
                payload = self._read_json_body()
                task = self.server.db.create_task(payload)
                self._send_json(HTTPStatus.CREATED, {"task": task})
                return

            if path == "/api/tasks/reorder":
                payload = self._read_json_body()
                if not isinstance(payload, dict):
                    raise ValidationError("Request body must be a JSON object.")
                self.server.db.reorder_tasks(payload.get("ordered_ids"))
                self._send_json(HTTPStatus.OK, {"reordered": True})
                return

            if path == "/api/tasks/clear-completed":
                deleted = self.server.db.clear_completed()
                self._send_json(HTTPStatus.OK, {"deleted": deleted})
                return

            match = TASK_SUBTASKS_RE.match(path)
            if match:
                task_id = int(match.group(1))
                payload = self._read_json_body()
                subtask = self.server.db.add_subtask(task_id, payload)
                self._send_json(HTTPStatus.CREATED, {"subtask": subtask})
                return

            self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")
        except Exception as exc:  # noqa: BLE001
            self._handle_exception(exc)

    def do_PATCH(self) -> None:  # noqa: N802
        path = urlparse(self.path).path

        try:
            match = TASK_DETAIL_RE.match(path)
            if match:
                task_id = int(match.group(1))
                payload = self._read_json_body()
                task = self.server.db.update_task(task_id, payload)
                self._send_json(HTTPStatus.OK, {"task": task})
                return

            sub_match = SUBTASK_DETAIL_RE.match(path)
            if sub_match:
                subtask_id = int(sub_match.group(1))
                payload = self._read_json_body()
                subtask = self.server.db.update_subtask(subtask_id, payload)
                self._send_json(HTTPStatus.OK, {"subtask": subtask})
                return

            self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")
        except Exception as exc:  # noqa: BLE001
            self._handle_exception(exc)

    def do_DELETE(self) -> None:  # noqa: N802
        path = urlparse(self.path).path

        try:
            match = TASK_DETAIL_RE.match(path)
            if match:
                task_id = int(match.group(1))
                self.server.db.delete_task(task_id)
                self._send_json(HTTPStatus.OK, {"deleted": True, "id": task_id})
                return

            sub_match = SUBTASK_DETAIL_RE.match(path)
            if sub_match:
                subtask_id = int(sub_match.group(1))
                self.server.db.delete_subtask(subtask_id)
                self._send_json(HTTPStatus.OK, {"deleted": True, "id": subtask_id})
                return

            self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")
        except Exception as exc:  # noqa: BLE001
            self._handle_exception(exc)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> TodoHTTPServer:
    """Create and configure the TodoHTTPServer instance."""
    db = TodoDatabase(db_path)
    return TodoHTTPServer((host, port), TodoRequestHandler, db=db)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Python To-Do List web server.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (default: 8000)")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to SQLite database file")
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port, db_path=args.db)
    actual_host, actual_port = server.server_address
    print(f"Taskflow To-Do server running at http://{actual_host}:{actual_port}")
    print(f"Database: {args.db}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
