"""Automated end-to-end HTTP test suite for PRIORITY AI."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

import database as db
import server


class PriorityAITestCase(unittest.TestCase):
    """Spins up a live localhost server backed by an isolated temporary SQLite DB."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        db.DB_PATH = Path(self.tmp_dir.name) / "test_priority_ai.db"
        db.init_db()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.PriorityAIHandler)
        self.port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp_dir.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_empty_dashboard_has_zero_fake_stats(self) -> None:
        status, data = self._req("GET", "/api/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(
            data["counts"],
            {"total": 0, "completed": 0, "pending": 0, "overdue": 0, "completion_rate": 0.0},
        )
        self.assertFalse(data["demo_mode"])
        self.assertEqual(data["todays_priorities"], [])
        self.assertTrue(all(d["completed_tasks"] == 0 for d in data["weekly_productivity"]))

    def test_frontend_static_assets_served(self) -> None:
        for path in ("/", "/static/styles.css", "/static/local_engine.js", "/static/app.js"):
            with urllib.request.urlopen(f"{self.base_url}{path}", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertGreater(len(resp.read()), 100)

    def test_task_crud_dependencies_readiness_and_completion(self) -> None:
        dl1 = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT18:00")
        st, res1 = self._req(
            "POST",
            "/api/tasks",
            {
                "title": "Research Distributed Systems Paper",
                "description": "Summarize Raft consensus invariants",
                "category": "Project",
                "course": "CS 450",
                "deadline": dl1,
                "importance": "High",
                "estimated_minutes": 90,
                "progress": 20,
                "readiness_notes": True,
                "readiness_docs": False,
                "readiness_materials": True,
            },
        )
        self.assertEqual(st, 200)
        tid1 = res1["task"]["id"]
        self.assertEqual(res1["task"]["readiness"]["status"], "Partially Ready")

        dl2 = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT18:00")
        st2, res2 = self._req(
            "POST",
            "/api/tasks",
            {
                "title": "Prepare Distributed Systems Presentation Slides",
                "description": "Slides on Raft consensus",
                "category": "Project",
                "course": "CS 450",
                "deadline": dl2,
                "importance": "Critical",
                "estimated_minutes": 60,
            },
        )
        self.assertEqual(st2, 200)
        tid2 = res2["task"]["id"]

        # Hidden dependency detector should catch Research -> Presentation
        _, intel = self._req("GET", "/api/intelligence/overview")
        hidden = intel["dependencies"]["hidden_suggestions"]
        self.assertTrue(any(h["from_id"] == tid1 and h["to_id"] == tid2 for h in hidden))

        # Link explicitly
        st_link, _ = self._req(
            "POST", "/api/intelligence/dependencies/link", {"prerequisite_id": tid1, "dependent_id": tid2}
        )
        self.assertEqual(st_link, 200)

        _, task_list = self._req("GET", "/api/tasks")
        t2 = next(t for t in task_list["tasks"] if t["id"] == tid2)
        self.assertEqual(t2["readiness"]["status"], "Blocked")

        # Complete task 1 -> updates productivity history
        st_comp, _ = self._req("POST", f"/api/tasks/{tid1}/complete", {"actual_minutes": 115})
        self.assertEqual(st_comp, 200)
        _, intel2 = self._req("GET", "/api/intelligence/overview")
        self.assertTrue(intel2["productivity"]["has_history"])
        self.assertEqual(intel2["productivity"]["sample_count"], 1)

        # Delete task 2
        st_del, _ = self._req("DELETE", f"/api/tasks/{tid2}")
        self.assertEqual(st_del, 200)

    def test_demo_mode_all_ten_features_and_chat(self) -> None:
        st, _ = self._req("POST", "/api/demo/load", {})
        self.assertEqual(st, 200)

        _, dash = self._req("GET", "/api/dashboard")
        self.assertTrue(dash["demo_mode"])
        self.assertGreater(dash["counts"]["total"], 5)
        self.assertGreaterEqual(dash["counts"]["overdue"], 1)

        _, tdata = self._req("GET", "/api/tasks")
        pending = [t for t in tdata["tasks"] if t["status"] != "completed"]
        target_id = pending[0]["id"]

        # Impact Simulator
        st_imp, sim = self._req("POST", "/api/intelligence/impact", {"task_id": target_id, "delay_hours": 48})
        self.assertEqual(st_imp, 200)
        self.assertIn(sim["risk_level"], ("Low", "Moderate", "High", "Critical"))
        self.assertEqual(len(sim["daily_comparison"]), 5)

        # Conflict Resolver
        st_conf, conf = self._req(
            "POST", "/api/intelligence/conflicts", {"task_ids": [pending[0]["id"], pending[1]["id"]]}
        )
        self.assertEqual(st_conf, 200)
        self.assertTrue(conf["has_conflicts"])

        # Event Recovery & Modifiable Schedule Block
        st_rec, rec = self._req(
            "POST",
            "/api/schedule/recover",
            {"event_description": "Power outage for 3 hours", "lost_hours_today": 3.0, "save_to_schedule": True},
        )
        self.assertEqual(st_rec, 200)
        self.assertIn("Reorganized", rec["recovery_summary"])
        self.assertGreater(len(rec["blocks"]), 0)

        block_id = rec["blocks"][0]["id"]
        st_upd, upd = self._req(
            "PUT", f"/api/schedule/blocks/{block_id}", {"locked": True, "duration_minutes": 45}
        )
        self.assertEqual(st_upd, 200)
        self.assertEqual(upd["block"]["locked"], 1)
        self.assertEqual(upd["block"]["duration_minutes"], 45)

        # What-If Simulator
        st_wif, wif = self._req(
            "POST",
            "/api/schedule/what-if",
            {
                "new_task": {"title": "Surprise Quiz Prep", "estimated_minutes": 120, "importance": "High"},
                "capacity_delta_hours": -1.0,
                "apply_changes": False,
            },
        )
        self.assertEqual(st_wif, 200)
        self.assertFalse(wif["applied"])

        # Postpone -> Delay Pattern Analyzer
        st_post, post = self._req("POST", f"/api/tasks/{target_id}/postpone", {"delay_hours": 12, "reason": "Test"})
        self.assertEqual(st_post, 200)
        self.assertIn("Postponed", post["message"])

        # AI Assistant Chat
        for q in (
            "What should I do first today?",
            "What happens if I postpone this assignment?",
            "Can you reorganize my schedule?",
        ):
            st_c, chat_res = self._req("POST", "/api/chat", {"message": q})
            self.assertEqual(st_c, 200)
            self.assertGreater(len(chat_res["reply"]), 20)

        # Clear demo mode -> back to 0 tasks
        st_clr, _ = self._req("POST", "/api/demo/clear", {})
        self.assertEqual(st_clr, 200)
        _, dash_after = self._req("GET", "/api/dashboard")
        self.assertFalse(dash_after["demo_mode"])
        self.assertEqual(dash_after["counts"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
