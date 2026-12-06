"""SQLite database layer for PRIORITY AI.

Manages persistent storage for student profiles, tasks, delay logs,
schedule blocks, productivity history, and AI assistant conversations.
Sample data is isolated behind an explicit Demo Mode toggle (`is_demo = 1`)
so production statistics always reflect real user data.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

DB_PATH = Path(os.environ.get("PRIORITY_AI_DB", Path(__file__).parent / "priority_ai.db"))


def _now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row factory and foreign keys enabled."""
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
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


def init_db() -> None:
    """Create tables if they do not exist and ensure a default user profile row exists."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS user_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                name TEXT NOT NULL DEFAULT 'Student',
                major TEXT NOT NULL DEFAULT 'Computer Science',
                daily_study_hours REAL NOT NULL DEFAULT 5.0,
                preferred_start_hour INTEGER NOT NULL DEFAULT 9,
                llm_provider TEXT NOT NULL DEFAULT 'local',
                llm_api_key TEXT NOT NULL DEFAULT '',
                llm_model TEXT NOT NULL DEFAULT '',
                demo_mode INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT 'Assignment',
                course TEXT NOT NULL DEFAULT '',
                deadline TEXT NOT NULL,
                importance TEXT NOT NULL DEFAULT 'Medium',
                estimated_minutes INTEGER NOT NULL DEFAULT 60,
                actual_minutes INTEGER,
                progress INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                readiness_notes INTEGER NOT NULL DEFAULT 0,
                readiness_docs INTEGER NOT NULL DEFAULT 0,
                readiness_materials INTEGER NOT NULL DEFAULT 0,
                readiness_notes_detail TEXT NOT NULL DEFAULT '',
                prerequisite_ids TEXT NOT NULL DEFAULT '[]',
                postpone_count INTEGER NOT NULL DEFAULT 0,
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS delay_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                postponed_hours REAL NOT NULL,
                old_deadline TEXT NOT NULL,
                new_deadline TEXT NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                is_demo INTEGER NOT NULL DEFAULT 0,
                logged_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS schedule_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                title TEXT NOT NULL,
                scheduled_date TEXT NOT NULL,
                start_hour REAL NOT NULL,
                duration_minutes INTEGER NOT NULL,
                locked INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS productivity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                category TEXT NOT NULL,
                importance TEXT NOT NULL DEFAULT 'Medium',
                estimated_minutes INTEGER NOT NULL,
                actual_minutes INTEGER NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 0,
                completed_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            """
        )

        existing = conn.execute("SELECT id FROM user_profile WHERE id = 1").fetchone()
        if not existing:
            conn.execute(
                """
                INSERT INTO user_profile (
                    id, name, major, daily_study_hours, preferred_start_hour,
                    llm_provider, llm_api_key, llm_model, demo_mode, updated_at
                ) VALUES (1, 'Alex Rivera', 'Computer Science', 5.0, 9, 'local', '', '', 0, ?)
                """,
                (_now_iso(),),
            )


def row_to_task(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite task row into a clean Python dictionary."""
    d = dict(row)
    try:
        d["prerequisite_ids"] = json.loads(d.get("prerequisite_ids") or "[]")
    except (json.JSONDecodeError, TypeError):
        d["prerequisite_ids"] = []
    d["readiness_notes"] = bool(d.get("readiness_notes"))
    d["readiness_docs"] = bool(d.get("readiness_docs"))
    d["readiness_materials"] = bool(d.get("readiness_materials"))
    d["is_demo"] = bool(d.get("is_demo"))
    return d


def get_profile(conn: sqlite3.Connection) -> dict[str, Any]:
    """Fetch user profile with masked API key status."""
    row = conn.execute("SELECT * FROM user_profile WHERE id = 1").fetchone()
    profile = dict(row)
    profile["has_api_key"] = bool(profile.get("llm_api_key"))
    profile["demo_mode"] = bool(profile.get("demo_mode"))
    return profile


def get_all_tasks(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all tasks ordered by deadline ascending."""
    rows = conn.execute("SELECT * FROM tasks ORDER BY deadline ASC, id ASC").fetchall()
    return [row_to_task(r) for r in rows]


def get_task_by_id(conn: sqlite3.Connection, task_id: int) -> dict[str, Any] | None:
    """Return a single task dictionary by ID or None."""
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return row_to_task(row) if row else None


def load_demo_data(conn: sqlite3.Connection) -> dict[str, Any]:
    """Populate realistic college student demo tasks, history, delays, and schedule.

    Clears any previous `is_demo = 1` rows first so reloading demo mode stays idempotent,
    while preserving any real user-created tasks if present.
    """
    clear_demo_data(conn)

    now = datetime.now().replace(minute=0, second=0, microsecond=0)

    def iso_offset(days: float = 0, hours: float = 0) -> str:
        return (now + timedelta(days=days, hours=hours)).strftime("%Y-%m-%dT%H:%M")

    # 1. Insert completed historical tasks over the last 6 days for real weekly chart & pattern predictor
    history_specs = [
        (
            "Linear Algebra Problem Set 4",
            "Eigenvalues, diagonalization, and orthogonal projection proofs.",
            "Assignment",
            "MATH 240",
            -5,
            "High",
            90,
            115,
            0,
        ),
        (
            "Operating Systems Lab 2: Process Scheduler",
            "Implement multi-level feedback queue in C and benchmark context switches.",
            "Lab",
            "CS 320",
            -4,
            "Critical",
            120,
            165,
            1,
        ),
        (
            "Cognitive Psychology Chapter 6 Reading",
            "Read working memory models and summarize 3 experimental findings.",
            "Reading",
            "PSYC 201",
            -3,
            "Low",
            45,
            40,
            0,
        ),
        (
            "Database Normalization Worksheet",
            "Convert schema to BCNF and write functional dependency proofs.",
            "Assignment",
            "CS 340",
            -2,
            "Medium",
            60,
            75,
            0,
        ),
        (
            "Software Engineering Sprint Retrospective",
            "Document team velocity, blockers, and test coverage improvements.",
            "Project",
            "CS 350",
            -1,
            "Medium",
            45,
            50,
            0,
        ),
    ]

    for title, desc, cat, course, day_off, imp, est, act, post_cnt in history_specs:
        comp_dt = (now + timedelta(days=day_off, hours=16)).strftime("%Y-%m-%dT%H:%M:%S")
        dl_dt = (now + timedelta(days=day_off, hours=23)).strftime("%Y-%m-%dT%H:%M")
        cur = conn.execute(
            """
            INSERT INTO tasks (
                title, description, category, course, deadline, importance,
                estimated_minutes, actual_minutes, progress, status,
                readiness_notes, readiness_docs, readiness_materials,
                readiness_notes_detail, prerequisite_ids, postpone_count,
                is_demo, created_at, updated_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 100, 'completed', 1, 1, 1, 'Completed and submitted', '[]', ?, 1, ?, ?, ?)
            """,
            (
                title,
                desc,
                cat,
                course,
                dl_dt,
                imp,
                est,
                act,
                post_cnt,
                (now + timedelta(days=day_off - 2)).isoformat(),
                comp_dt,
                comp_dt,
            ),
        )
        tid = cur.lastrowid
        conn.execute(
            """
            INSERT INTO productivity_logs (
                task_id, category, importance, estimated_minutes, actual_minutes, is_demo, completed_at
            ) VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (tid, cat, imp, est, act, comp_dt),
        )

    # 2. Insert active, overdue, dependent, and partially-ready tasks for rich AI decisions
    # Overdue task (high urgency)
    cur_overdue = conn.execute(
        """
        INSERT INTO tasks (
            title, description, category, course, deadline, importance,
            estimated_minutes, progress, status,
            readiness_notes, readiness_docs, readiness_materials,
            readiness_notes_detail, prerequisite_ids, postpone_count,
            is_demo, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 1, 1, 1, ?, '[]', 2, 1, ?, ?)
        """,
        (
            "Submit Ethics Case Study Reflection",
            "Write 900-word analysis on algorithmic fairness in healthcare triage.",
            "Assignment",
            "PHIL 210",
            iso_offset(days=-1, hours=2),
            "High",
            75,
            40,
            "Rubric PDF and lecture notes ready in Drive.",
            iso_offset(days=-5),
            _now_iso(),
        ),
    )
    overdue_id = cur_overdue.lastrowid

    # Task A: Research step (prerequisite for presentation!)
    cur_res = conn.execute(
        """
        INSERT INTO tasks (
            title, description, category, course, deadline, importance,
            estimated_minutes, progress, status,
            readiness_notes, readiness_docs, readiness_materials,
            readiness_notes_detail, prerequisite_ids, postpone_count,
            is_demo, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 1, 1, 1, ?, '[]', 1, 1, ?, ?)
        """,
        (
            "AI Capstone Literature Research & Benchmarks",
            "Gather 6 peer-reviewed papers and benchmark accuracy metrics before building slides.",
            "Project",
            "CS 410",
            iso_offset(days=1, hours=10),
            "Critical",
            120,
            35,
            "IEEE library access verified; Zotero bibliography open.",
            iso_offset(days=-4),
            _now_iso(),
        ),
    )
    res_id = cur_res.lastrowid

    # Task B: Dependent presentation (explicitly linked + also detectable!)
    cur_pres = conn.execute(
        """
        INSERT INTO tasks (
            title, description, category, course, deadline, importance,
            estimated_minutes, progress, status,
            readiness_notes, readiness_docs, readiness_materials,
            readiness_notes_detail, prerequisite_ids, postpone_count,
            is_demo, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 1, 0, 1, ?, ?, 0, 1, ?, ?)
        """,
        (
            "Prepare AI Capstone Presentation Slides",
            "Design 14-slide deck summarizing benchmark results and architecture diagram.",
            "Project",
            "CS 410",
            iso_offset(days=2, hours=9),
            "Critical",
            90,
            10,
            "Missing final benchmark table from literature research.",
            json.dumps([res_id]),
            iso_offset(days=-3),
            _now_iso(),
        ),
    )
    pres_id = cur_pres.lastrowid

    # Task C: Competing deadline Exam Prep (Conflict Resolver showcase!)
    cur_exam = conn.execute(
        """
        INSERT INTO tasks (
            title, description, category, course, deadline, importance,
            estimated_minutes, progress, status,
            readiness_notes, readiness_docs, readiness_materials,
            readiness_notes_detail, prerequisite_ids, postpone_count,
            is_demo, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 1, 1, 1, ?, '[]', 0, 1, ?, ?)
        """,
        (
            "Database Systems Midterm Practice Exam",
            "Complete timed past paper covering B+ Trees, transactions, and isolation levels.",
            "Exam Prep",
            "CS 340",
            iso_offset(days=1, hours=14),
            "Critical",
            150,
            20,
            "Past paper PDF + solution key downloaded.",
            iso_offset(days=-3),
            _now_iso(),
        ),
    )

    # Task D: Lab with missing materials (Readiness Detector showcase!)
    cur_lab = conn.execute(
        """
        INSERT INTO tasks (
            title, description, category, course, deadline, importance,
            estimated_minutes, progress, status,
            readiness_notes, readiness_docs, readiness_materials,
            readiness_notes_detail, prerequisite_ids, postpone_count,
            is_demo, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, 0, 1, ?, '[]', 3, 1, ?, ?)
        """,
        (
            "Embedded Systems Arduino Sensor Calibration Lab",
            "Wire ultrasonic sensor, record 50 samples, and plot error curve.",
            "Lab",
            "ECE 220",
            iso_offset(days=3, hours=17),
            "High",
            110,
            0,
            "Still need TA starter sketch and calibration datasheet.",
            iso_offset(days=-6),
            _now_iso(),
        ),
    )
    lab_id = cur_lab.lastrowid

    # Task E: Hidden dependency candidate (NOT explicitly linked so Hidden Dependency Detector discovers it!)
    conn.execute(
        """
        INSERT INTO tasks (
            title, description, category, course, deadline, importance,
            estimated_minutes, progress, status,
            readiness_notes, readiness_docs, readiness_materials,
            readiness_notes_detail, prerequisite_ids, postpone_count,
            is_demo, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 1, 1, 1, ?, '[]', 0, 1, ?, ?)
        """,
        (
            "Rehearse AI Capstone Presentation & Q&A",
            "Practice timing for 10-minute demo talk and prepare defense answers.",
            "Project",
            "CS 410",
            iso_offset(days=2, hours=18),
            "High",
            45,
            0,
            "Timer and rubric sheet ready.",
            iso_offset(days=-2),
            _now_iso(),
        ),
    )

    # Task F: Missing estimated time / partial metadata (Confidence Indicator showcase!)
    conn.execute(
        """
        INSERT INTO tasks (
            title, description, category, course, deadline, importance,
            estimated_minutes, progress, status,
            readiness_notes, readiness_docs, readiness_materials,
            readiness_notes_detail, prerequisite_ids, postpone_count,
            is_demo, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, 1, 0, ?, '[]', 1, 1, ?, ?)
        """,
        (
            "Draft Scholarship Personal Statement",
            "",
            "Personal",
            "",
            iso_offset(days=5, hours=20),
            "Medium",
            0,
            15,
            "",
            iso_offset(days=-2),
            _now_iso(),
        ),
    )

    # 3. Insert realistic delay logs for Repeated Delay Pattern Analyzer
    delay_entries = [
        (lab_id, 24, iso_offset(days=1), iso_offset(days=2), "Missing lab datasheet from TA"),
        (lab_id, 24, iso_offset(days=2), iso_offset(days=3), "Felt overwhelmed starting hardware setup"),
        (overdue_id, 18, iso_offset(days=-2), iso_offset(days=-1, hours=2), "Underestimated reading time for citations"),
        (res_id, 12, iso_offset(days=0, hours=22), iso_offset(days=1, hours=10), "Group meeting ran late"),
    ]
    for tid, hrs, old_d, new_d, reason in delay_entries:
        conn.execute(
            """
            INSERT INTO delay_logs (task_id, postponed_hours, old_deadline, new_deadline, reason, is_demo, logged_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (tid, hrs, old_d, new_d, reason, _now_iso()),
        )

    conn.execute("UPDATE user_profile SET demo_mode = 1, updated_at = ? WHERE id = 1", (_now_iso(),))
    return {"loaded": True, "pres_id": pres_id}


def clear_demo_data(conn: sqlite3.Connection) -> None:
    """Remove all demo rows while preserving user-created tasks."""
    conn.execute("DELETE FROM schedule_blocks WHERE is_demo = 1")
    conn.execute("DELETE FROM delay_logs WHERE is_demo = 1")
    conn.execute("DELETE FROM productivity_logs WHERE is_demo = 1")
    conn.execute("DELETE FROM tasks WHERE is_demo = 1")
    conn.execute("UPDATE user_profile SET demo_mode = 0, updated_at = ? WHERE id = 1", (_now_iso(),))


def reset_all_data(conn: sqlite3.Connection) -> None:
    """Erase all tasks, logs, schedule blocks, and chat messages (fresh clean state)."""
    conn.execute("DELETE FROM schedule_blocks")
    conn.execute("DELETE FROM delay_logs")
    conn.execute("DELETE FROM productivity_logs")
    conn.execute("DELETE FROM tasks")
    conn.execute("DELETE FROM chat_messages")
    conn.execute("UPDATE user_profile SET demo_mode = 0, updated_at = ? WHERE id = 1", (_now_iso(),))
