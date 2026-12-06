"""Shared API request handlers for PRIORITY AI.

Used by both the zero-dependency Python stdlib server (`server.py`) and
the FastAPI entrypoint (`app.py`) so all business logic lives in one place.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

import database as db
import engine


class APIError(Exception):
    """HTTP-mapped application error."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _load_state(conn) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    profile = db.get_profile(conn)
    tasks = db.get_all_tasks(conn)
    delay_logs = [dict(r) for r in conn.execute("SELECT * FROM delay_logs ORDER BY id DESC").fetchall()]
    prod_logs = [dict(r) for r in conn.execute("SELECT * FROM productivity_logs ORDER BY id DESC").fetchall()]
    return profile, tasks, delay_logs, prod_logs


def _save_schedule_blocks(conn, blocks: list[dict[str, Any]], preserve_locked: bool = True, is_demo: bool = False) -> None:
    if preserve_locked:
        conn.execute("DELETE FROM schedule_blocks WHERE locked = 0")
    else:
        conn.execute("DELETE FROM schedule_blocks")

    now_iso = datetime.now().replace(microsecond=0).isoformat()
    for b in blocks:
        if preserve_locked and b.get("locked"):
            continue
        conn.execute(
            """
            INSERT INTO schedule_blocks (
                task_id, title, scheduled_date, start_hour, duration_minutes, locked, notes, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                b.get("task_id"),
                b["title"],
                b["scheduled_date"],
                float(b["start_hour"]),
                int(b["duration_minutes"]),
                1 if b.get("locked") else 0,
                b.get("notes", ""),
                1 if is_demo else 0,
                now_iso,
            ),
        )


def _require_str(payload: dict[str, Any], key: str) -> str:
    val = (payload.get(key) or "").strip()
    if not val:
        raise APIError(422, f"Field '{key}' is required.")
    return val


# ---------------------------------------------------------------------------
# Endpoint Handlers
# ---------------------------------------------------------------------------

def health() -> dict[str, str]:
    return {"status": "ok", "system": "PRIORITY AI"}


def get_dashboard() -> dict[str, Any]:
    with db.get_conn() as conn:
        profile, tasks, delay_logs, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        return engine.compute_dashboard_summary(tasks, scored, delay_logs, prod_logs, profile)


def list_tasks(status: str | None = None, importance: str | None = None, search: str | None = None) -> dict[str, Any]:
    with db.get_conn() as conn:
        _, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        if status and status != "all":
            if status == "overdue":
                scored = [t for t in scored if t["is_overdue"]]
            else:
                scored = [t for t in scored if t["status"] == status]
        if importance and importance != "all":
            scored = [t for t in scored if t["importance"] == importance]
        if search and search.strip():
            q = search.strip().lower()
            scored = [
                t for t in scored
                if q in t["title"].lower()
                or q in (t.get("description") or "").lower()
                or q in (t.get("course") or "").lower()
            ]
        return {"tasks": scored}


def create_task(payload: dict[str, Any]) -> dict[str, Any]:
    title = _require_str(payload, "title")
    deadline = _require_str(payload, "deadline")
    est = max(0, min(2400, int(payload.get("estimated_minutes") if payload.get("estimated_minutes") is not None else 60)))
    prog = max(0, min(100, int(payload.get("progress") or 0)))
    prereqs = [int(p) for p in (payload.get("prerequisite_ids") or [])]
    now_iso = datetime.now().replace(microsecond=0).isoformat()

    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks (
                title, description, category, course, deadline, importance,
                estimated_minutes, progress, status,
                readiness_notes, readiness_docs, readiness_materials,
                readiness_notes_detail, prerequisite_ids, postpone_count,
                is_demo, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, 0, 0, ?, ?)
            """,
            (
                title,
                (payload.get("description") or "").strip(),
                payload.get("category") or "Assignment",
                (payload.get("course") or "").strip(),
                deadline,
                payload.get("importance") or "Medium",
                est,
                prog,
                1 if payload.get("readiness_notes") else 0,
                1 if payload.get("readiness_docs") else 0,
                1 if payload.get("readiness_materials") else 0,
                (payload.get("readiness_notes_detail") or "").strip(),
                json.dumps(prereqs),
                now_iso,
                now_iso,
            ),
        )
        tid = cur.lastrowid
        _, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        created = next((t for t in scored if t["id"] == tid), None)
        return {"message": "Task created successfully.", "task": created}


def update_task(task_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    with db.get_conn() as conn:
        existing = db.get_task_by_id(conn, task_id)
        if not existing:
            raise APIError(404, "Task not found.")

        updates: dict[str, Any] = {"updated_at": datetime.now().replace(microsecond=0).isoformat()}
        for field in (
            "title", "description", "category", "course", "deadline",
            "importance", "estimated_minutes", "actual_minutes", "progress",
            "status", "readiness_notes_detail",
        ):
            if field in payload and payload[field] is not None:
                val = payload[field]
                updates[field] = val.strip() if isinstance(val, str) else val

        for bfield in ("readiness_notes", "readiness_docs", "readiness_materials"):
            if bfield in payload and payload[bfield] is not None:
                updates[bfield] = 1 if payload[bfield] else 0

        if "prerequisite_ids" in payload and payload["prerequisite_ids"] is not None:
            filtered = [int(p) for p in payload["prerequisite_ids"] if int(p) != task_id]
            updates["prerequisite_ids"] = json.dumps(filtered)

        if updates.get("progress") == 100 and updates.get("status") != "pending":
            updates["status"] = "completed"
            updates["completed_at"] = updates["updated_at"]
        elif updates.get("status") == "completed" and existing["status"] != "completed":
            updates["progress"] = 100
            updates["completed_at"] = updates["updated_at"]
        elif updates.get("status") == "pending" and existing["status"] == "completed":
            updates["completed_at"] = None

        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", (*updates.values(), task_id))

        _, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        updated = next((t for t in scored if t["id"] == task_id), None)
        return {"message": "Task updated successfully.", "task": updated}


def delete_task(task_id: int) -> dict[str, str]:
    with db.get_conn() as conn:
        existing = db.get_task_by_id(conn, task_id)
        if not existing:
            raise APIError(404, "Task not found.")
        for t in db.get_all_tasks(conn):
            prereqs = t.get("prerequisite_ids") or []
            if task_id in prereqs:
                new_p = [p for p in prereqs if p != task_id]
                conn.execute("UPDATE tasks SET prerequisite_ids = ? WHERE id = ?", (json.dumps(new_p), t["id"]))
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return {"message": f"Deleted '{existing['title']}'."}


def complete_task(task_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    now_iso = datetime.now().replace(microsecond=0).isoformat()
    with db.get_conn() as conn:
        existing = db.get_task_by_id(conn, task_id)
        if not existing:
            raise APIError(404, "Task not found.")
        actual = int(payload.get("actual_minutes") or existing.get("estimated_minutes") or 60)
        conn.execute(
            """
            UPDATE tasks
            SET status = 'completed', progress = 100, actual_minutes = ?, completed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (actual, now_iso, now_iso, task_id),
        )
        conn.execute(
            """
            INSERT INTO productivity_logs (
                task_id, category, importance, estimated_minutes, actual_minutes, is_demo, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                existing.get("category") or "General",
                existing.get("importance") or "Medium",
                max(15, int(existing.get("estimated_minutes") or actual)),
                actual,
                1 if existing.get("is_demo") else 0,
                now_iso,
            ),
        )
        return {"message": f"Marked '{existing['title']}' as completed ({actual}m logged)."}


def postpone_task(task_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    delay_hours = float(payload.get("delay_hours") or 0)
    if delay_hours <= 0:
        raise APIError(422, "delay_hours must be greater than 0.")
    now_iso = datetime.now().replace(microsecond=0).isoformat()
    with db.get_conn() as conn:
        existing = db.get_task_by_id(conn, task_id)
        if not existing:
            raise APIError(404, "Task not found.")
        old_dl = existing["deadline"]
        new_dl = (engine.parse_dt(old_dl) + timedelta(hours=delay_hours)).strftime("%Y-%m-%dT%H:%M")
        conn.execute(
            "UPDATE tasks SET deadline = ?, postpone_count = postpone_count + 1, updated_at = ? WHERE id = ?",
            (new_dl, now_iso, task_id),
        )
        conn.execute(
            """
            INSERT INTO delay_logs (task_id, postponed_hours, old_deadline, new_deadline, reason, is_demo, logged_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                delay_hours,
                old_dl,
                new_dl,
                (payload.get("reason") or "").strip(),
                1 if existing.get("is_demo") else 0,
                now_iso,
            ),
        )
        return {
            "message": f"Postponed '{existing['title']}' by {delay_hours:g}h to {new_dl.replace('T', ' ')}.",
            "new_deadline": new_dl,
        }


def get_intelligence_overview() -> dict[str, Any]:
    with db.get_conn() as conn:
        profile, tasks, delay_logs, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        return {
            "scored_tasks": scored,
            "dependencies": engine.detect_dependencies(tasks),
            "productivity": engine.predict_productivity_patterns(tasks, prod_logs),
            "delay_patterns": engine.analyze_delay_patterns(tasks, delay_logs),
            "conflicts": engine.resolve_priority_conflicts(scored),
            "daily_study_hours": profile["daily_study_hours"],
        }


def simulate_impact(payload: dict[str, Any]) -> dict[str, Any]:
    task_id = int(payload.get("task_id") or 0)
    delay_hours = float(payload.get("delay_hours") or 24.0)
    with db.get_conn() as conn:
        profile, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        res = engine.simulate_decision_impact(
            scored,
            task_id=task_id,
            delay_hours=delay_hours,
            daily_capacity_hours=float(profile["daily_study_hours"]),
        )
        if "error" in res:
            raise APIError(404, res["error"])
        return res


def link_dependency(payload: dict[str, Any]) -> dict[str, str]:
    pre_id = int(payload.get("prerequisite_id") or 0)
    dep_id = int(payload.get("dependent_id") or 0)
    if pre_id == dep_id:
        raise APIError(400, "A task cannot depend on itself.")
    with db.get_conn() as conn:
        dep_task = db.get_task_by_id(conn, dep_id)
        pre_task = db.get_task_by_id(conn, pre_id)
        if not dep_task or not pre_task:
            raise APIError(404, "Task not found.")
        prereqs = list(dep_task.get("prerequisite_ids") or [])
        if pre_id not in prereqs:
            prereqs.append(pre_id)
            conn.execute(
                "UPDATE tasks SET prerequisite_ids = ?, updated_at = ? WHERE id = ?",
                (json.dumps(prereqs), datetime.now().replace(microsecond=0).isoformat(), dep_id),
            )
        return {"message": f"Linked '{pre_task['title']}' as prerequisite for '{dep_task['title']}'."}


def resolve_conflicts(payload: dict[str, Any]) -> dict[str, Any]:
    task_ids = [int(i) for i in (payload.get("task_ids") or [])]
    with db.get_conn() as conn:
        _, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        return engine.resolve_priority_conflicts(scored, task_ids or None)


def get_schedule() -> dict[str, Any]:
    with db.get_conn() as conn:
        profile, tasks, _, prod_logs = _load_state(conn)
        saved = [
            dict(r) for r in conn.execute("SELECT * FROM schedule_blocks ORDER BY scheduled_date ASC, start_hour ASC").fetchall()
        ]
        scored = engine.score_all_tasks(tasks, prod_logs)
        locked = [b for b in saved if b.get("locked")]
        generated = engine.generate_schedule(
            scored,
            daily_capacity_hours=float(profile["daily_study_hours"]),
            preferred_start_hour=int(profile["preferred_start_hour"]),
            locked_blocks=locked,
        )
        if saved:
            return {
                "blocks": saved,
                "is_saved": True,
                "at_risk_tasks": generated["at_risk_tasks"],
                "unscheduled_tasks": generated["unscheduled_tasks"],
                "daily_study_hours": profile["daily_study_hours"],
            }
        return {
            "blocks": generated["blocks"],
            "is_saved": False,
            "at_risk_tasks": generated["at_risk_tasks"],
            "unscheduled_tasks": generated["unscheduled_tasks"],
            "daily_study_hours": profile["daily_study_hours"],
        }


def generate_and_save_schedule() -> dict[str, Any]:
    with db.get_conn() as conn:
        profile, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        locked = [dict(r) for r in conn.execute("SELECT * FROM schedule_blocks WHERE locked = 1").fetchall()]
        plan = engine.generate_schedule(
            scored,
            daily_capacity_hours=float(profile["daily_study_hours"]),
            preferred_start_hour=int(profile["preferred_start_hour"]),
            locked_blocks=locked,
        )
        _save_schedule_blocks(conn, plan["blocks"], preserve_locked=True, is_demo=bool(profile["demo_mode"]))
        saved = [
            dict(r) for r in conn.execute("SELECT * FROM schedule_blocks ORDER BY scheduled_date ASC, start_hour ASC").fetchall()
        ]
        plan["blocks"] = saved
        plan["message"] = f"Generated and saved {len(saved)} study blocks."
        return plan


def add_schedule_block(payload: dict[str, Any]) -> dict[str, Any]:
    title = _require_str(payload, "title")
    scheduled_date = _require_str(payload, "scheduled_date")
    now_iso = datetime.now().replace(microsecond=0).isoformat()
    with db.get_conn() as conn:
        profile = db.get_profile(conn)
        cur = conn.execute(
            """
            INSERT INTO schedule_blocks (
                task_id, title, scheduled_date, start_hour, duration_minutes, locked, notes, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.get("task_id"),
                title,
                scheduled_date,
                float(payload.get("start_hour") or 10.0),
                int(payload.get("duration_minutes") or 60),
                1 if payload.get("locked", True) else 0,
                (payload.get("notes") or "").strip(),
                1 if profile["demo_mode"] else 0,
                now_iso,
            ),
        )
        row = dict(conn.execute("SELECT * FROM schedule_blocks WHERE id = ?", (cur.lastrowid,)).fetchone())
        return {"message": "Schedule block added.", "block": row}


def update_schedule_block(block_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    with db.get_conn() as conn:
        existing = conn.execute("SELECT * FROM schedule_blocks WHERE id = ?", (block_id,)).fetchone()
        if not existing:
            raise APIError(404, "Schedule block not found.")
        updates: dict[str, Any] = {}
        for field in ("scheduled_date", "start_hour", "duration_minutes", "notes"):
            if field in payload and payload[field] is not None:
                updates[field] = payload[field]
        if "locked" in payload and payload["locked"] is not None:
            updates["locked"] = 1 if payload["locked"] else 0
        if updates:
            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(f"UPDATE schedule_blocks SET {set_clause} WHERE id = ?", (*updates.values(), block_id))
        updated = dict(conn.execute("SELECT * FROM schedule_blocks WHERE id = ?", (block_id,)).fetchone())
        return {"message": "Schedule block updated.", "block": updated}


def delete_schedule_block(block_id: int) -> dict[str, str]:
    with db.get_conn() as conn:
        cur = conn.execute("DELETE FROM schedule_blocks WHERE id = ?", (block_id,))
        if cur.rowcount == 0:
            raise APIError(404, "Schedule block not found.")
        return {"message": "Schedule block removed."}


def recover_unexpected_event(payload: dict[str, Any]) -> dict[str, Any]:
    desc = _require_str(payload, "event_description")
    with db.get_conn() as conn:
        profile, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        locked = [dict(r) for r in conn.execute("SELECT * FROM schedule_blocks WHERE locked = 1").fetchall()]
        plan = engine.recover_schedule(
            scored_tasks=scored,
            event_description=desc,
            lost_hours_today=float(payload.get("lost_hours_today") or 0.0),
            reduced_daily_hours=payload.get("reduced_daily_hours"),
            affected_date=payload.get("affected_date"),
            lost_hours_on_date=float(payload.get("lost_hours_on_date") or 0.0),
            preferred_start_hour=int(profile["preferred_start_hour"]),
            default_daily_hours=float(profile["daily_study_hours"]),
            locked_blocks=locked,
        )
        if payload.get("save_to_schedule", True):
            _save_schedule_blocks(conn, plan["blocks"], preserve_locked=True, is_demo=bool(profile["demo_mode"]))
            plan["blocks"] = [
                dict(r) for r in conn.execute("SELECT * FROM schedule_blocks ORDER BY scheduled_date ASC, start_hour ASC").fetchall()
            ]
        return plan


def run_what_if(payload: dict[str, Any]) -> dict[str, Any]:
    with db.get_conn() as conn:
        profile, tasks, _, prod_logs = _load_state(conn)
        result = engine.simulate_what_if(
            tasks=tasks,
            productivity_logs=prod_logs,
            daily_capacity_hours=float(profile["daily_study_hours"]),
            preferred_start_hour=int(profile["preferred_start_hour"]),
            new_task=payload.get("new_task"),
            modify_task_id=payload.get("modify_task_id"),
            new_deadline=payload.get("new_deadline"),
            new_estimated_minutes=payload.get("new_estimated_minutes"),
            capacity_delta_hours=float(payload.get("capacity_delta_hours") or 0.0),
        )
        if payload.get("apply_changes"):
            now_iso = datetime.now().replace(microsecond=0).isoformat()
            mod_id = payload.get("modify_task_id")
            if mod_id:
                if payload.get("new_deadline"):
                    conn.execute(
                        "UPDATE tasks SET deadline = ?, updated_at = ? WHERE id = ?",
                        (payload["new_deadline"], now_iso, mod_id),
                    )
                if payload.get("new_estimated_minutes"):
                    conn.execute(
                        "UPDATE tasks SET estimated_minutes = ?, updated_at = ? WHERE id = ?",
                        (int(payload["new_estimated_minutes"]), now_iso, mod_id),
                    )
            nt = payload.get("new_task")
            if nt and (nt.get("title") or "").strip():
                conn.execute(
                    """
                    INSERT INTO tasks (
                        title, description, category, course, deadline, importance,
                        estimated_minutes, progress, status,
                        readiness_notes, readiness_docs, readiness_materials,
                        prerequisite_ids, postpone_count, is_demo, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'pending', 1, 1, 1, '[]', 0, 0, ?, ?)
                    """,
                    (
                        nt["title"].strip(),
                        nt.get("description", ""),
                        nt.get("category", "Assignment"),
                        nt.get("course", ""),
                        nt.get("deadline") or (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT18:00"),
                        nt.get("importance", "High"),
                        int(nt.get("estimated_minutes") or 90),
                        now_iso,
                        now_iso,
                    ),
                )
            _save_schedule_blocks(conn, result["simulated_blocks"], preserve_locked=False, is_demo=bool(profile["demo_mode"]))
            result["applied"] = True
        else:
            result["applied"] = False
        return result


def get_chat_history() -> dict[str, Any]:
    with db.get_conn() as conn:
        rows = conn.execute("SELECT * FROM chat_messages ORDER BY id ASC LIMIT 80").fetchall()
        messages = []
        for r in rows:
            d = dict(r)
            try:
                d["metadata"] = json.loads(d.get("metadata_json") or "{}")
            except json.JSONDecodeError:
                d["metadata"] = {}
            messages.append(d)
        return {"messages": messages}


def send_chat(payload: dict[str, Any]) -> dict[str, Any]:
    message = _require_str(payload, "message")
    now_iso = datetime.now().replace(microsecond=0).isoformat()
    with db.get_conn() as conn:
        profile, tasks, delay_logs, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)

        conn.execute(
            "INSERT INTO chat_messages (role, content, metadata_json, created_at) VALUES ('user', ?, '{}', ?)",
            (message, now_iso),
        )
        result = engine.ai_assistant_reply(
            question=message,
            tasks=tasks,
            scored_tasks=scored,
            delay_logs=delay_logs,
            productivity_logs=prod_logs,
            profile=profile,
        )
        meta = {"engine": result["engine"], "suggested_action": result.get("suggested_action")}
        conn.execute(
            "INSERT INTO chat_messages (role, content, metadata_json, created_at) VALUES ('assistant', ?, ?, ?)",
            (result["reply"], json.dumps(meta), datetime.now().replace(microsecond=0).isoformat()),
        )
        return result


def clear_chat() -> dict[str, str]:
    with db.get_conn() as conn:
        conn.execute("DELETE FROM chat_messages")
        return {"message": "Conversation history cleared."}


def read_profile() -> dict[str, Any]:
    with db.get_conn() as conn:
        p = db.get_profile(conn)
        p["llm_api_key"] = "••••••••" if p.get("llm_api_key") else ""
        return p


def update_profile(payload: dict[str, Any]) -> dict[str, Any]:
    with db.get_conn() as conn:
        updates: dict[str, Any] = {}
        for k in ("name", "major", "daily_study_hours", "preferred_start_hour", "llm_provider", "llm_model", "llm_api_key"):
            if k in payload and payload[k] is not None:
                if k == "llm_api_key" and payload[k] == "••••••••":
                    continue
                updates[k] = payload[k]
        if updates:
            updates["updated_at"] = datetime.now().replace(microsecond=0).isoformat()
            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(f"UPDATE user_profile SET {set_clause} WHERE id = 1", tuple(updates.values()))
        p = db.get_profile(conn)
        p["llm_api_key"] = "••••••••" if p.get("llm_api_key") else ""
        return {"message": "Settings saved.", "profile": p}


def enable_demo_mode() -> dict[str, Any]:
    with db.get_conn() as conn:
        db.load_demo_data(conn)
        profile, tasks, _, prod_logs = _load_state(conn)
        scored = engine.score_all_tasks(tasks, prod_logs)
        plan = engine.generate_schedule(
            scored,
            daily_capacity_hours=float(profile["daily_study_hours"]),
            preferred_start_hour=int(profile["preferred_start_hour"]),
        )
        _save_schedule_blocks(conn, plan["blocks"], preserve_locked=False, is_demo=True)
        return {"message": "Demo Mode activated with sample college tasks & history."}


def disable_demo_mode() -> dict[str, str]:
    with db.get_conn() as conn:
        db.clear_demo_data(conn)
        return {"message": "Demo Mode cleared. Only your real tasks remain."}


def reset_workspace() -> dict[str, str]:
    with db.get_conn() as conn:
        db.reset_all_data(conn)
        return {"message": "All tasks, schedules, and logs reset to a clean state."}
