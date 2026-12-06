"""Zero-dependency Python HTTP server for PRIORITY AI on localhost.

Serves static assets from ./static and dispatches /api/* routes to handlers.py.
Run directly via `python server.py` (default http://127.0.0.1:8000).
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import database as db
import handlers

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"


class PriorityAIHandler(BaseHTTPRequestHandler):
    """HTTP request handler supporting JSON API routes and static frontend files."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Concise server logging
        print(f"[{self.log_date_time_string()}] {format % args}")

    def _send_json(self, status_code: int, payload: Any) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json(404, {"detail": "File not found."})
            return
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            ctype = "application/octet-stream"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8" if ctype.startswith("text/") or ctype == "application/javascript" else ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError as exc:
            raise handlers.APIError(400, f"Invalid JSON body: {exc}") from exc

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        # Serve static frontend
        if method == "GET" and not path.startswith("/api/"):
            if path == "/" or path == "/index.html":
                self._send_file(STATIC_DIR / "index.html")
                return
            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                target = (STATIC_DIR / rel).resolve()
                if STATIC_DIR.resolve() not in target.parents:
                    self._send_json(403, {"detail": "Forbidden"})
                    return
                self._send_file(target)
                return
            self._send_json(404, {"detail": "Not found."})
            return

        try:
            body = self._read_json_body() if method in ("POST", "PUT", "PATCH") else {}

            if method == "GET" and path == "/api/health":
                return self._send_json(200, handlers.health())
            if method == "GET" and path == "/api/dashboard":
                return self._send_json(200, handlers.get_dashboard())
            if method == "GET" and path == "/api/tasks":
                return self._send_json(
                    200,
                    handlers.list_tasks(
                        status=qs.get("status"),
                        importance=qs.get("importance"),
                        search=qs.get("search"),
                    ),
                )
            if method == "POST" and path == "/api/tasks":
                return self._send_json(200, handlers.create_task(body))

            m = re.fullmatch(r"/api/tasks/(\d+)", path)
            if m:
                tid = int(m.group(1))
                if method == "PUT":
                    return self._send_json(200, handlers.update_task(tid, body))
                if method == "DELETE":
                    return self._send_json(200, handlers.delete_task(tid))

            m = re.fullmatch(r"/api/tasks/(\d+)/complete", path)
            if m and method == "POST":
                return self._send_json(200, handlers.complete_task(int(m.group(1)), body))

            m = re.fullmatch(r"/api/tasks/(\d+)/postpone", path)
            if m and method == "POST":
                return self._send_json(200, handlers.postpone_task(int(m.group(1)), body))

            if method == "GET" and path == "/api/intelligence/overview":
                return self._send_json(200, handlers.get_intelligence_overview())
            if method == "POST" and path == "/api/intelligence/impact":
                return self._send_json(200, handlers.simulate_impact(body))
            if method == "POST" and path == "/api/intelligence/dependencies/link":
                return self._send_json(200, handlers.link_dependency(body))
            if method == "POST" and path == "/api/intelligence/conflicts":
                return self._send_json(200, handlers.resolve_conflicts(body))

            if method == "GET" and path == "/api/schedule":
                return self._send_json(200, handlers.get_schedule())
            if method == "POST" and path == "/api/schedule/generate":
                return self._send_json(200, handlers.generate_and_save_schedule())
            if method == "POST" and path == "/api/schedule/blocks":
                return self._send_json(200, handlers.add_schedule_block(body))

            m = re.fullmatch(r"/api/schedule/blocks/(\d+)", path)
            if m:
                bid = int(m.group(1))
                if method == "PUT":
                    return self._send_json(200, handlers.update_schedule_block(bid, body))
                if method == "DELETE":
                    return self._send_json(200, handlers.delete_schedule_block(bid))

            if method == "POST" and path == "/api/schedule/recover":
                return self._send_json(200, handlers.recover_unexpected_event(body))
            if method == "POST" and path == "/api/schedule/what-if":
                return self._send_json(200, handlers.run_what_if(body))

            if method == "GET" and path == "/api/chat":
                return self._send_json(200, handlers.get_chat_history())
            if method == "POST" and path == "/api/chat":
                return self._send_json(200, handlers.send_chat(body))
            if method == "DELETE" and path == "/api/chat":
                return self._send_json(200, handlers.clear_chat())

            if method == "GET" and path == "/api/profile":
                return self._send_json(200, handlers.read_profile())
            if method == "PUT" and path == "/api/profile":
                return self._send_json(200, handlers.update_profile(body))

            if method == "POST" and path == "/api/demo/load":
                return self._send_json(200, handlers.enable_demo_mode())
            if method == "POST" and path == "/api/demo/clear":
                return self._send_json(200, handlers.disable_demo_mode())
            if method == "POST" and path == "/api/reset":
                return self._send_json(200, handlers.reset_workspace())

            self._send_json(404, {"detail": f"Unknown endpoint: {method} {path}"})
        except handlers.APIError as exc:
            self._send_json(exc.status_code, {"detail": exc.detail})
        except Exception as exc:
            self._send_json(500, {"detail": f"Internal server error: {exc}"})

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    db.init_db()
    server = ThreadingHTTPServer((host, port), PriorityAIHandler)
    print(f"PRIORITY AI running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down PRIORITY AI server.")
        server.server_close()


if __name__ == "__main__":
    run_port = int(os.environ.get("PORT", "8000"))
    run_host = os.environ.get("HOST", "0.0.0.0" if "PORT" in os.environ else "127.0.0.1")
    run_server(host=run_host, port=run_port)
