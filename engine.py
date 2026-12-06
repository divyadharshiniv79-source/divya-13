"""PRIORITY AI Intelligence & Decision Engine.

Implements multi-factor priority scoring, confidence evaluation, deadline
buffer intelligence, hidden dependency detection, productivity pattern
prediction, readiness evaluation, delay pattern analysis, priority conflict
resolution, decision impact simulation, unexpected-event schedule recovery,
what-if schedule simulation, and personalized AI assistant reasoning.
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

IMPORTANCE_WEIGHTS: dict[str, float] = {
    "Critical": 1.0,
    "High": 0.78,
    "Medium": 0.52,
    "Low": 0.28,
}

# Ordered workflow phases for Hidden Dependency Detection
WORKFLOW_STAGES: list[tuple[int, str, tuple[str, ...]]] = [
    (1, "Research & Gathering", ("research", "literature", "read", "reading", "notes", "gather", "survey", "syllabus")),
    (2, "Planning & Design", ("outline", "design", "architecture", "plan", "proposal", "setup", "wire", "schema")),
    (3, "Execution & Drafting", ("draft", "write", "implement", "code", "build", "solve", "calibrate", "experiment", "prepare")),
    (4, "Review & Testing", ("test", "debug", "review", "edit", "proofread", "verify", "benchmark")),
    (5, "Delivery & Presentation", ("slides", "presentation", "rehearse", "practice", "submit", "upload", "demo", "defense")),
]

STOP_WORDS = {
    "the", "and", "for", "with", "into", "from", "that", "this", "your", "about",
    "task", "tasks", "complete", "finish", "work", "study", "prepare", "make",
}


def parse_dt(dt_str: str | None, fallback: datetime | None = None) -> datetime:
    """Parse ISO date or datetime strings reliably."""
    if not dt_str:
        return fallback or datetime.now()
    cleaned = dt_str.strip().replace("Z", "")
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(cleaned[:19], fmt)
            if fmt == "%Y-%m-%d":
                parsed = parsed.replace(hour=23, minute=59)
            return parsed
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return fallback or datetime.now()


def _remaining_minutes(task: dict[str, Any], predicted_minutes: int | None = None) -> int:
    est = predicted_minutes if predicted_minutes and predicted_minutes > 0 else (task.get("estimated_minutes") or 60)
    progress = max(0, min(100, int(task.get("progress") or 0)))
    rem = int(math.ceil(est * (1.0 - progress / 100.0)))
    return max(10, rem) if task.get("status") != "completed" else 0


# ---------------------------------------------------------------------------
# 3. Personal Productivity Pattern Predictor
# ---------------------------------------------------------------------------

def predict_productivity_patterns(
    tasks: list[dict[str, Any]],
    productivity_logs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Analyze completed task logs to compute estimation accuracy & time predictions."""
    if not productivity_logs:
        return {
            "has_history": False,
            "sample_count": 0,
            "overall_multiplier": 1.0,
            "accuracy_pct": None,
            "category_stats": [],
            "task_predictions": [],
            "insight": "No completed task duration history yet. Complete tasks with actual time logged to unlock personalized time predictions.",
        }

    ratios: list[float] = []
    by_cat: dict[str, list[tuple[int, int]]] = defaultdict(list)

    for log in productivity_logs:
        est = max(1, int(log.get("estimated_minutes") or 60))
        act = max(1, int(log.get("actual_minutes") or est))
        ratios.append(act / est)
        by_cat[log.get("category") or "General"].append((est, act))

    overall_mult = round(sum(ratios) / len(ratios), 2)
    abs_errors = [abs(1.0 - r) for r in ratios]
    accuracy_pct = round(max(0.0, (1.0 - sum(abs_errors) / len(abs_errors)) * 100.0), 1)

    category_stats = []
    cat_multipliers: dict[str, float] = {}
    for cat, pairs in sorted(by_cat.items()):
        cat_ratios = [a / e for e, a in pairs]
        mult = round(sum(cat_ratios) / len(cat_ratios), 2)
        cat_multipliers[cat] = mult
        avg_est = round(sum(e for e, _ in pairs) / len(pairs))
        avg_act = round(sum(a for _, a in pairs) / len(pairs))
        bias_label = (
            f"+{round((mult - 1) * 100)}% longer than estimated"
            if mult > 1.05
            else f"{round((1 - mult) * 100)}% faster than estimated"
            if mult < 0.95
            else "On target"
        )
        category_stats.append(
            {
                "category": cat,
                "completed_count": len(pairs),
                "multiplier": mult,
                "avg_estimated_minutes": avg_est,
                "avg_actual_minutes": avg_act,
                "bias_label": bias_label,
            }
        )

    task_predictions = []
    for t in tasks:
        if t.get("status") == "completed":
            continue
        est = int(t.get("estimated_minutes") or 0)
        cat = t.get("category") or "General"
        mult = cat_multipliers.get(cat, overall_mult)
        base_est = est if est > 0 else 60
        predicted = int(round(base_est * mult / 5.0) * 5)
        task_predictions.append(
            {
                "task_id": t["id"],
                "title": t["title"],
                "category": cat,
                "user_estimated_minutes": est,
                "predicted_minutes": max(15, predicted),
                "multiplier_used": mult,
                "used_category_history": cat in cat_multipliers,
            }
        )

    if overall_mult > 1.12:
        insight = (
            f"Across {len(ratios)} completed tasks, you take ~{overall_mult}x your estimated time "
            f"(accuracy {accuracy_pct}%). Priority AI automatically scales schedule durations to prevent overload."
        )
    elif overall_mult < 0.9:
        insight = (
            f"Across {len(ratios)} completed tasks, you finish ~{round((1 - overall_mult) * 100)}% faster than estimated "
            f"(accuracy {accuracy_pct}%)."
        )
    else:
        insight = f"Your time estimates are well calibrated ({accuracy_pct}% accuracy across {len(ratios)} completed tasks)."

    return {
        "has_history": True,
        "sample_count": len(ratios),
        "overall_multiplier": overall_mult,
        "accuracy_pct": accuracy_pct,
        "category_stats": category_stats,
        "task_predictions": task_predictions,
        "insight": insight,
    }


# ---------------------------------------------------------------------------
# 5. Task Readiness Detector
# ---------------------------------------------------------------------------

def analyze_task_readiness(task: dict[str, Any], task_map: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Check whether notes, docs, materials, and prerequisite tasks are ready."""
    missing: list[str] = []
    blocked_prereqs: list[dict[str, Any]] = []

    has_notes = bool(task.get("readiness_notes"))
    has_docs = bool(task.get("readiness_docs"))
    has_materials = bool(task.get("readiness_materials"))

    if not has_notes:
        missing.append("Study notes / instructions")
    if not has_docs:
        missing.append("Required documents / files")
    if not has_materials:
        missing.append("Tools / materials")

    prereq_ids = task.get("prerequisite_ids") or []
    for pid in prereq_ids:
        pt = task_map.get(pid)
        if pt and pt.get("status") != "completed":
            blocked_prereqs.append({"id": pt["id"], "title": pt["title"], "progress": pt.get("progress", 0)})

    if blocked_prereqs:
        missing.append(f"Prerequisite task(s): {', '.join(p['title'] for p in blocked_prereqs)}")

    # Score: 3 resource checks (25 pts each = 75) + prereqs (25 pts)
    score = 0
    if has_notes:
        score += 25
    if has_docs:
        score += 25
    if has_materials:
        score += 25
    if not blocked_prereqs:
        score += 25

    if blocked_prereqs:
        status = "Blocked"
    elif score >= 95:
        status = "Ready"
    elif score >= 50:
        status = "Partially Ready"
    else:
        status = "Unprepared"

    return {
        "score": score,
        "status": status,
        "has_notes": has_notes,
        "has_docs": has_docs,
        "has_materials": has_materials,
        "blocked_prerequisites": blocked_prereqs,
        "missing_items": missing,
    }


# ---------------------------------------------------------------------------
# 2. Hidden Task Dependency Detector
# ---------------------------------------------------------------------------

def _title_tokens(task: dict[str, Any]) -> set[str]:
    text = f"{task.get('title', '')} {task.get('description', '')}".lower()
    words = set(re.findall(r"[a-z]{3,}", text))
    return words - STOP_WORDS


def _workflow_stage(task: dict[str, Any]) -> tuple[int, str] | None:
    text = f"{task.get('title', '')} {task.get('description', '')}".lower()
    for stage_num, stage_name, keywords in WORKFLOW_STAGES:
        if any(re.search(rf"\b{kw}\b", text) for kw in keywords):
            return stage_num, stage_name
    return None


def detect_dependencies(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect explicit and hidden sequential dependencies among tasks."""
    task_map = {t["id"]: t for t in tasks}
    explicit_links: list[dict[str, Any]] = []
    hidden_suggestions: list[dict[str, Any]] = []
    downstream_counts: dict[int, int] = defaultdict(int)

    for t in tasks:
        for pid in t.get("prerequisite_ids") or []:
            if pid in task_map and pid != t["id"]:
                downstream_counts[pid] += 1
                explicit_links.append(
                    {
                        "from_id": pid,
                        "from_title": task_map[pid]["title"],
                        "from_status": task_map[pid]["status"],
                        "to_id": t["id"],
                        "to_title": t["title"],
                        "to_status": t["status"],
                        "type": "explicit",
                        "reason": "Configured prerequisite link",
                    }
                )

    pending = [t for t in tasks if t.get("status") != "completed"]
    for i, a in enumerate(pending):
        stage_a = _workflow_stage(a)
        tokens_a = _title_tokens(a)
        course_a = (a.get("course") or "").strip().lower()
        for b in pending:
            if a["id"] == b["id"]:
                continue
            if a["id"] in (b.get("prerequisite_ids") or []):
                continue  # already explicit

            stage_b = _workflow_stage(b)
            tokens_b = _title_tokens(b)
            shared_tokens = sorted(tokens_a & tokens_b)
            same_course = bool(course_a and course_a == (b.get("course") or "").strip().lower())

            # Detect natural ordering: earlier workflow stage -> later stage with shared topic/course
            if stage_a and stage_b and stage_a[0] < stage_b[0]:
                if same_course or len(shared_tokens) >= 1:
                    confidence = 60
                    if same_course:
                        confidence += 18
                    confidence += min(18, len(shared_tokens) * 9)
                    dl_a = parse_dt(a["deadline"])
                    dl_b = parse_dt(b["deadline"])
                    deadline_warning = dl_a > dl_b
                    if not deadline_warning:
                        confidence += 4

                    reason = (
                        f"'{a['title']}' ({stage_a[1]}) logically precedes "
                        f"'{b['title']}' ({stage_b[1]})"
                    )
                    if same_course:
                        reason += f" in {a.get('course')}"
                    if shared_tokens:
                        reason += f" (shared topic: {', '.join(shared_tokens[:3])})"
                    if deadline_warning:
                        reason += " — Warning: prerequisite deadline is currently after dependent task!"

                    hidden_suggestions.append(
                        {
                            "from_id": a["id"],
                            "from_title": a["title"],
                            "to_id": b["id"],
                            "to_title": b["title"],
                            "from_stage": stage_a[1],
                            "to_stage": stage_b[1],
                            "confidence": min(96, confidence),
                            "deadline_inversion_warning": deadline_warning,
                            "reason": reason,
                        }
                    )

    # Deduplicate and sort by confidence
    hidden_suggestions.sort(key=lambda x: x["confidence"], reverse=True)
    return {
        "explicit_links": explicit_links,
        "hidden_suggestions": hidden_suggestions,
        "downstream_counts": dict(downstream_counts),
    }


# ---------------------------------------------------------------------------
# 8. Deadline Buffer Intelligence & 10. Priority Confidence Indicator
# ---------------------------------------------------------------------------

def compute_buffer_intelligence(
    task: dict[str, Any],
    now: datetime,
    overrun_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Recommend a personal target completion date earlier than the official deadline."""
    deadline_dt = parse_dt(task.get("deadline"), now + timedelta(days=3))
    est_mins = max(15, int(task.get("estimated_minutes") or 60))
    scaled_mins = int(round(est_mins * max(1.0, overrun_multiplier)))
    imp = task.get("importance") or "Medium"

    # Base buffer hours: scales with duration + importance + delay history
    imp_hours = {"Critical": 18, "High": 12, "Medium": 8, "Low": 4}.get(imp, 8)
    duration_buffer_hours = max(4.0, (scaled_mins / 60.0) * 2.5)
    delay_penalty_hours = min(18.0, int(task.get("postpone_count") or 0) * 4.0)

    total_buffer_hours = round(imp_hours + duration_buffer_hours + delay_penalty_hours, 1)

    hours_until_deadline = (deadline_dt - now).total_seconds() / 3600.0
    if hours_until_deadline <= 0:
        target_dt = now
        buffer_status = "Overdue"
    else:
        # Don't push target date into the past unless deadline is closer than desired buffer
        effective_buffer = min(total_buffer_hours, max(1.0, hours_until_deadline * 0.45))
        target_dt = deadline_dt - timedelta(hours=effective_buffer)
        hours_to_target = (target_dt - now).total_seconds() / 3600.0
        if hours_to_target <= 6:
            buffer_status = "Critical"
        elif hours_to_target <= 24:
            buffer_status = "Tight"
        else:
            buffer_status = "Healthy"

    return {
        "official_deadline": deadline_dt.strftime("%Y-%m-%dT%H:%M"),
        "recommended_target": target_dt.strftime("%Y-%m-%dT%H:%M"),
        "buffer_hours": total_buffer_hours,
        "buffer_status": buffer_status,
        "hours_until_deadline": round(hours_until_deadline, 1),
    }


def evaluate_priority_confidence(
    task: dict[str, Any],
    has_productivity_history: bool,
) -> dict[str, Any]:
    """Compute AI confidence score (0-100) and identify missing task information."""
    missing_fields: list[str] = []
    score = 100

    if not task.get("estimated_minutes") or int(task.get("estimated_minutes") or 0) <= 0:
        score -= 24
        missing_fields.append("Estimated completion time")
    if not (task.get("description") or "").strip():
        score -= 14
        missing_fields.append("Task description / scope")
    if not (task.get("course") or "").strip():
        score -= 10
        missing_fields.append("Course or subject tag")
    if not (task.get("readiness_notes") or task.get("readiness_docs") or task.get("readiness_materials")):
        score -= 16
        missing_fields.append("Readiness checklist (notes/docs/materials)")
    if not has_productivity_history:
        score -= 10
        missing_fields.append("Personal historical completion data")

    score = max(25, min(98, score))
    level = "High" if score >= 80 else "Medium" if score >= 55 else "Low"
    return {
        "confidence_pct": score,
        "confidence_level": level,
        "missing_info": missing_fields,
    }


# ---------------------------------------------------------------------------
# Core Priority Scoring Engine
# ---------------------------------------------------------------------------

def score_all_tasks(
    tasks: list[dict[str, Any]],
    productivity_logs: list[dict[str, Any]],
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Score and rank every task with explainable breakdowns, buffers, readiness, and confidence."""
    now = now or datetime.now()
    task_map = {t["id"]: t for t in tasks}
    prod = predict_productivity_patterns(tasks, productivity_logs)
    pred_map = {p["task_id"]: p for p in prod["task_predictions"]}
    deps = detect_dependencies(tasks)
    downstream_counts = deps["downstream_counts"]

    enriched: list[dict[str, Any]] = []
    for t in tasks:
        readiness = analyze_task_readiness(t, task_map)
        pred_info = pred_map.get(t["id"])
        pred_mins = pred_info["predicted_minutes"] if pred_info else max(30, int(t.get("estimated_minutes") or 60))
        mult = pred_info["multiplier_used"] if pred_info else prod["overall_multiplier"]
        buffer = compute_buffer_intelligence(t, now, mult)
        confidence = evaluate_priority_confidence(t, prod["has_history"])

        dl = parse_dt(t.get("deadline"), now + timedelta(days=3))
        hours_left = (dl - now).total_seconds() / 3600.0
        is_overdue = t.get("status") != "completed" and hours_left < 0

        if t.get("status") == "completed":
            priority_score = 0.0
            urgency_score = 0.0
            reasons = ["Task is completed."]
        else:
            # Urgency (0..40)
            if hours_left <= 0:
                urgency_score = 40.0
            elif hours_left <= 12:
                urgency_score = 37.0
            elif hours_left <= 24:
                urgency_score = 33.0
            elif hours_left <= 48:
                urgency_score = 26.0
            elif hours_left <= 96:
                urgency_score = 18.0
            else:
                urgency_score = max(5.0, 18.0 - (hours_left - 96.0) / 24.0)

            # Importance (0..26)
            imp_score = IMPORTANCE_WEIGHTS.get(t.get("importance") or "Medium", 0.52) * 26.0

            # Downstream dependency impact (0..14)
            down_cnt = downstream_counts.get(t["id"], 0)
            dep_score = min(14.0, down_cnt * 8.0)

            # Delay risk / procrastination momentum (0..10)
            post_cnt = int(t.get("postpone_count") or 0)
            delay_score = min(10.0, post_cnt * 3.5)

            # Effort & progress urgency (0..10)
            rem_mins = _remaining_minutes(t, pred_mins)
            effort_pressure = min(10.0, (rem_mins / max(1.0, max(6.0, hours_left) * 60.0)) * 24.0)

            # Readiness adjustment: blocked prerequisites lower immediate actionability
            readiness_adj = 0.0
            if readiness["blocked_prerequisites"]:
                readiness_adj = -18.0
            elif readiness["score"] < 50:
                readiness_adj = -6.0

            priority_score = round(
                max(5.0, min(100.0, urgency_score + imp_score + dep_score + delay_score + effort_pressure + readiness_adj)),
                1,
            )

            reasons = []
            if is_overdue:
                reasons.append(f"Overdue by {abs(round(hours_left, 1))}h — immediate recovery needed")
            elif hours_left <= 24:
                reasons.append(f"Due in {max(1, round(hours_left))}h (inside 24h critical window)")
            elif buffer["buffer_status"] in ("Critical", "Tight"):
                reasons.append(f"Approaching personal target buffer ({buffer['recommended_target'].replace('T', ' ')})")

            if t.get("importance") in ("Critical", "High"):
                reasons.append(f"{t['importance']} academic importance")
            if down_cnt > 0:
                reasons.append(f"Unlocks {down_cnt} dependent downstream task(s)")
            if post_cnt >= 2:
                reasons.append(f"Postponed {post_cnt} times — high delay risk")
            if readiness["blocked_prerequisites"]:
                reasons.append("Blocked by incomplete prerequisite task")
            elif readiness["score"] < 75:
                reasons.append(f"Missing readiness items ({', '.join(readiness['missing_items'][:2])})")

        item = dict(t)
        item.update(
            {
                "priority_score": priority_score,
                "is_overdue": is_overdue,
                "hours_until_deadline": round(hours_left, 1),
                "predicted_minutes": pred_mins,
                "remaining_minutes": _remaining_minutes(t, pred_mins),
                "readiness": readiness,
                "buffer": buffer,
                "confidence": confidence,
                "downstream_dependents": downstream_counts.get(t["id"], 0),
                "priority_reasons": reasons,
            }
        )
        enriched.append(item)

    enriched.sort(key=lambda x: (x["status"] == "completed", -x["priority_score"], x["hours_until_deadline"]))
    return enriched


# ---------------------------------------------------------------------------
# 6. Repeated Delay Pattern Analyzer
# ---------------------------------------------------------------------------

def analyze_delay_patterns(
    tasks: list[dict[str, Any]],
    delay_logs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Identify repeatedly postponed tasks, friction categories, and practical fixes."""
    task_map = {t["id"]: t for t in tasks}
    repeated_tasks = [t for t in tasks if int(t.get("postpone_count") or 0) >= 1 and t.get("status") != "completed"]
    repeated_tasks.sort(key=lambda x: (-int(x.get("postpone_count") or 0), x.get("deadline", "")))

    by_category: dict[str, int] = defaultdict(int)
    reasons_freq: dict[str, int] = defaultdict(int)
    total_delayed_hours = 0.0

    for t in tasks:
        if int(t.get("postpone_count") or 0) > 0:
            by_category[t.get("category") or "General"] += int(t.get("postpone_count") or 0)

    for log in delay_logs:
        total_delayed_hours += float(log.get("postponed_hours") or 0)
        reason = (log.get("reason") or "").strip()
        if reason:
            reasons_freq[reason] += 1

    suggestions: list[dict[str, Any]] = []
    for t in repeated_tasks[:5]:
        cnt = int(t.get("postpone_count") or 0)
        readiness = analyze_task_readiness(t, task_map)
        if not readiness["has_notes"] or not readiness["has_docs"]:
            strategy = "Gather missing notes/files first as a 10-minute setup task before starting the main work."
        elif int(t.get("estimated_minutes") or 60) >= 90:
            strategy = "Break into 25-minute micro-milestones and complete just the first 15% today to overcome inertia."
        else:
            strategy = "Schedule this at the start of your preferred study window before low-energy hours."

        suggestions.append(
            {
                "task_id": t["id"],
                "title": t["title"],
                "category": t.get("category"),
                "postpone_count": cnt,
                "risk_level": "Chronic" if cnt >= 3 else "Moderate" if cnt == 2 else "Watch",
                "recommended_fix": strategy,
            }
        )

    top_friction_cat = max(by_category.items(), key=lambda kv: kv[1])[0] if by_category else None

    return {
        "total_postponements": sum(int(t.get("postpone_count") or 0) for t in tasks),
        "total_delayed_hours": round(total_delayed_hours, 1),
        "top_friction_category": top_friction_cat,
        "category_breakdown": [{"category": k, "postponements": v} for k, v in sorted(by_category.items(), key=lambda kv: -kv[1])],
        "top_reasons": [{"reason": k, "count": v} for k, v in sorted(reasons_freq.items(), key=lambda kv: -kv[1])[:4]],
        "task_interventions": suggestions,
    }


# ---------------------------------------------------------------------------
# 7. Priority Conflict Resolver
# ---------------------------------------------------------------------------

def resolve_priority_conflicts(
    scored_tasks: list[dict[str, Any]],
    task_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Compare competing pending tasks and recommend which should be completed first."""
    pending = [t for t in scored_tasks if t.get("status") != "completed"]
    if len(pending) < 2:
        return {
            "has_conflicts": False,
            "candidates": pending,
            "winner": pending[0] if pending else None,
            "explanation": "Add at least two pending tasks to compare competing priorities.",
        }

    if task_ids:
        selected = [t for t in pending if t["id"] in task_ids]
        if len(selected) < 2:
            selected = pending[:3]
    else:
        # Automatically find tasks with deadlines within 48h of each other or top contenders
        selected = pending[:3]

    # Score comparison matrix
    ranked = sorted(
        selected,
        key=lambda t: (
            bool(t["readiness"]["blocked_prerequisites"]),
            -t["priority_score"],
            t["hours_until_deadline"],
        ),
    )
    winner = ranked[0]
    runner_up = ranked[1]

    reasons = []
    if winner["is_overdue"] and not runner_up["is_overdue"]:
        reasons.append(f"'{winner['title']}' is already overdue")
    elif winner["hours_until_deadline"] < runner_up["hours_until_deadline"]:
        diff = round(runner_up["hours_until_deadline"] - winner["hours_until_deadline"], 1)
        reasons.append(f"its deadline arrives {diff}h sooner")

    if winner["downstream_dependents"] > runner_up["downstream_dependents"]:
        reasons.append(f"completing it unblocks {winner['downstream_dependents']} downstream task(s)")
    if IMPORTANCE_WEIGHTS.get(winner["importance"], 0) > IMPORTANCE_WEIGHTS.get(runner_up["importance"], 0):
        reasons.append(f"it carries higher importance ({winner['importance']} vs {runner_up['importance']})")
    if not winner["readiness"]["blocked_prerequisites"] and runner_up["readiness"]["blocked_prerequisites"]:
        reasons.append("it is immediately actionable while the alternative is blocked by a prerequisite")
    if not reasons:
        reasons.append(f"it achieves a higher composite priority score ({winner['priority_score']} vs {runner_up['priority_score']})")

    explanation = (
        f"Complete '{winner['title']}' first because {', and '.join(reasons)}. "
        f"Recommended target buffer: {winner['buffer']['recommended_target'].replace('T', ' ')}."
    )

    return {
        "has_conflicts": True,
        "candidates": [
            {
                "id": t["id"],
                "title": t["title"],
                "course": t.get("course") or t.get("category"),
                "priority_score": t["priority_score"],
                "importance": t["importance"],
                "hours_until_deadline": t["hours_until_deadline"],
                "remaining_minutes": t["remaining_minutes"],
                "readiness_score": t["readiness"]["score"],
                "readiness_status": t["readiness"]["status"],
                "downstream_dependents": t["downstream_dependents"],
                "confidence_pct": t["confidence"]["confidence_pct"],
            }
            for t in ranked
        ],
        "winner_id": winner["id"],
        "winner_title": winner["title"],
        "explanation": explanation,
    }


# ---------------------------------------------------------------------------
# 1. AI Decision Impact Simulator
# ---------------------------------------------------------------------------

def simulate_decision_impact(
    scored_tasks: list[dict[str, Any]],
    task_id: int,
    delay_hours: float,
    daily_capacity_hours: float = 5.0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Simulate postponing a task by `delay_hours` and evaluate cascading risks."""
    now = now or datetime.now()
    target = next((t for t in scored_tasks if t["id"] == task_id), None)
    if not target:
        return {"error": "Task not found"}

    orig_dl = parse_dt(target["deadline"], now + timedelta(days=1))
    # Simulate delaying the planned start / personal deadline by delay_hours
    simulated_start = now + timedelta(hours=delay_hours)
    rem_hours = target["remaining_minutes"] / 60.0
    simulated_finish = simulated_start + timedelta(hours=rem_hours)

    hours_margin_after = (orig_dl - simulated_finish).total_seconds() / 3600.0
    buffer_dt = parse_dt(target["buffer"]["recommended_target"], orig_dl)
    breaks_buffer = simulated_finish > buffer_dt
    misses_deadline = simulated_finish > orig_dl

    # Compute workload per day (next 5 days) before vs after postponement
    today_date = now.date()
    days = [(today_date + timedelta(days=i)).isoformat() for i in range(5)]
    before_load = {d: 0.0 for d in days}
    after_load = {d: 0.0 for d in days}

    for t in scored_tasks:
        if t.get("status") == "completed":
            continue
        t_dl = parse_dt(t["deadline"], now + timedelta(days=1)).date()
        # Assign work to day before/on deadline (clamped to 5-day window)
        work_day = max(today_date, min(today_date + timedelta(days=4), t_dl))
        hrs = round(t["remaining_minutes"] / 60.0, 2)
        before_load[work_day.isoformat()] += hrs

        if t["id"] == task_id:
            shifted_day = max(today_date, min(today_date + timedelta(days=4), simulated_start.date()))
            after_load[shifted_day.isoformat()] += hrs
        else:
            after_load[work_day.isoformat()] += hrs

    # Check downstream dependent tasks affected
    affected_dependents = [
        {"id": t["id"], "title": t["title"], "deadline": t["deadline"]}
        for t in scored_tasks
        if t.get("status") != "completed" and task_id in (t.get("prerequisite_ids") or [])
    ]

    # Competing tasks on the new target day
    target_day_iso = max(today_date, min(today_date + timedelta(days=4), simulated_start.date())).isoformat()
    peak_after = round(after_load[target_day_iso], 2)
    peak_before = round(before_load[target_day_iso], 2)
    overload_pct = round(((peak_after - peak_before) / max(0.5, daily_capacity_hours)) * 100.0, 1)

    if misses_deadline:
        risk_level = "Critical"
    elif breaks_buffer or peak_after > daily_capacity_hours * 1.15 or affected_dependents:
        risk_level = "High"
    elif peak_after > daily_capacity_hours * 0.85:
        risk_level = "Moderate"
    else:
        risk_level = "Low"

    impacts = []
    if misses_deadline:
        impacts.append(
            f"Postponing by {delay_hours:g}h leaves insufficient time before the official deadline "
            f"({abs(round(hours_margin_after, 1))}h shortfall)."
        )
    elif breaks_buffer:
        impacts.append("Erodes your AI safety buffer completely, leaving zero room for unexpected interruptions.")
    else:
        impacts.append(f"Retains {round(hours_margin_after, 1)}h margin before the official deadline.")

    if peak_after > daily_capacity_hours:
        impacts.append(
            f"Daily workload on {target_day_iso} spikes to {peak_after}h "
            f"(exceeding your {daily_capacity_hours}h study capacity by {round(peak_after - daily_capacity_hours, 1)}h)."
        )
    if affected_dependents:
        impacts.append(
            f"Delays {len(affected_dependents)} dependent task(s): "
            + ", ".join(d["title"] for d in affected_dependents)
        )

    return {
        "task_id": task_id,
        "task_title": target["title"],
        "delay_hours": delay_hours,
        "risk_level": risk_level,
        "misses_deadline": misses_deadline,
        "breaks_buffer": breaks_buffer,
        "hours_margin_after": round(hours_margin_after, 1),
        "workload_spike_pct": overload_pct,
        "affected_dependents": affected_dependents,
        "impacts": impacts,
        "daily_comparison": [
            {
                "date": d,
                "before_hours": round(before_load[d], 2),
                "after_hours": round(after_load[d], 2),
                "capacity_hours": daily_capacity_hours,
            }
            for d in days
        ],
    }


# ---------------------------------------------------------------------------
# 4. Schedule Generator & Unexpected Event Recovery Planner
# ---------------------------------------------------------------------------

def generate_schedule(
    scored_tasks: list[dict[str, Any]],
    daily_capacity_hours: float = 5.0,
    preferred_start_hour: int = 9,
    locked_blocks: list[dict[str, Any]] | None = None,
    lost_hours_today: float = 0.0,
    blocked_dates: dict[str, float] | None = None,
    horizon_days: int = 7,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Allocate pending tasks across upcoming days respecting capacity, dependencies, and locks."""
    now = now or datetime.now()
    today = now.date()
    locked_blocks = locked_blocks or []
    blocked_dates = blocked_dates or {}

    # Track remaining available minutes per day
    day_capacity_mins: dict[str, int] = {}
    day_next_hour: dict[str, float] = {}
    blocks: list[dict[str, Any]] = []

    for i in range(horizon_days):
        d_iso = (today + timedelta(days=i)).isoformat()
        cap_hrs = float(daily_capacity_hours)
        if i == 0:
            # Remaining study hours today considering current hour and lost_hours_today
            cap_hrs = max(0.0, cap_hrs - float(lost_hours_today))
        if d_iso in blocked_dates:
            cap_hrs = max(0.0, cap_hrs - float(blocked_dates[d_iso]))
        day_capacity_mins[d_iso] = int(round(cap_hrs * 60))
        start_hr = float(preferred_start_hour)
        if i == 0:
            start_hr = max(start_hr, float(now.hour + (1 if now.minute > 15 else 0)))
        day_next_hour[d_iso] = min(22.0, start_hr)

    # Account for locked blocks first
    locked_minutes_by_task: dict[int, int] = defaultdict(int)
    for lb in locked_blocks:
        d_iso = lb["scheduled_date"]
        dur = int(lb["duration_minutes"])
        if d_iso in day_capacity_mins:
            day_capacity_mins[d_iso] = max(0, day_capacity_mins[d_iso] - dur)
            day_next_hour[d_iso] = max(day_next_hour[d_iso], float(lb["start_hour"]) + dur / 60.0)
        if lb.get("task_id"):
            locked_minutes_by_task[int(lb["task_id"])] += dur
        blocks.append(dict(lb))

    # Topologically sort pending tasks (prerequisites before dependents, then priority_score desc)
    pending = [t for t in scored_tasks if t.get("status") != "completed"]
    pending_ids = {t["id"] for t in pending}
    scheduled_finish_day: dict[int, int] = {}
    at_risk_tasks: list[dict[str, Any]] = []
    unscheduled_tasks: list[dict[str, Any]] = []

    # Simple multi-pass allocation ensuring prerequisites finish on or before dependent start
    remaining_pool = list(pending)
    ordered: list[dict[str, Any]] = []
    visited: set[int] = set()
    while remaining_pool:
        progressed = False
        for idx, t in enumerate(remaining_pool):
            prereqs = [p for p in (t.get("prerequisite_ids") or []) if p in pending_ids]
            if all(p in visited for p in prereqs):
                ordered.append(t)
                visited.add(t["id"])
                remaining_pool.pop(idx)
                progressed = True
                break
        if not progressed:
            # Break cycle by priority
            t = remaining_pool.pop(0)
            ordered.append(t)
            visited.add(t["id"])

    for t in ordered:
        rem = max(0, t["remaining_minutes"] - locked_minutes_by_task.get(t["id"], 0))
        if rem == 0:
            continue

        earliest_day_idx = 0
        for pid in t.get("prerequisite_ids") or []:
            if pid in scheduled_finish_day:
                earliest_day_idx = max(earliest_day_idx, scheduled_finish_day[pid])

        dl_date = parse_dt(t["deadline"], now + timedelta(days=3)).date()
        last_day_scheduled = earliest_day_idx

        # Split large tasks into realistic 30-90 min study sessions
        while rem > 0:
            placed = False
            for d_idx in range(earliest_day_idx, horizon_days):
                d_iso = (today + timedelta(days=d_idx)).isoformat()
                avail = day_capacity_mins[d_iso]
                if avail >= 15 and day_next_hour[d_iso] < 23.0:
                    chunk = min(rem, avail, 90 if rem > 90 else rem)
                    chunk = max(15, int(round(chunk / 5.0) * 5))
                    if chunk > avail:
                        chunk = avail
                    blocks.append(
                        {
                            "task_id": t["id"],
                            "title": t["title"],
                            "course": t.get("course") or t.get("category"),
                            "importance": t.get("importance"),
                            "priority_score": t["priority_score"],
                            "scheduled_date": d_iso,
                            "start_hour": round(day_next_hour[d_iso], 2),
                            "duration_minutes": int(chunk),
                            "locked": False,
                            "notes": f"AI scheduled ({t['importance']} priority)",
                        }
                    )
                    day_capacity_mins[d_iso] -= int(chunk)
                    day_next_hour[d_iso] += chunk / 60.0 + 0.25  # 15m break between blocks
                    rem -= int(chunk)
                    last_day_scheduled = d_idx
                    placed = True
                    break
            if not placed:
                break

        scheduled_finish_day[t["id"]] = last_day_scheduled
        finish_date = today + timedelta(days=last_day_scheduled)

        if rem > 0:
            unscheduled_tasks.append(
                {
                    "task_id": t["id"],
                    "title": t["title"],
                    "unplaced_minutes": rem,
                    "deadline": t["deadline"],
                    "reason": "Exceeds total study capacity in the 7-day window",
                }
            )
        elif finish_date > dl_date:
            at_risk_tasks.append(
                {
                    "task_id": t["id"],
                    "title": t["title"],
                    "scheduled_finish": finish_date.isoformat(),
                    "deadline": t["deadline"],
                    "reason": "Scheduled completion falls after the official deadline",
                }
            )

    blocks.sort(key=lambda b: (b["scheduled_date"], b["start_hour"]))
    return {
        "blocks": blocks,
        "at_risk_tasks": at_risk_tasks,
        "unscheduled_tasks": unscheduled_tasks,
        "day_remaining_capacity": day_capacity_mins,
        "total_scheduled_minutes": sum(b["duration_minutes"] for b in blocks),
    }


def recover_schedule(
    scored_tasks: list[dict[str, Any]],
    event_description: str,
    lost_hours_today: float,
    reduced_daily_hours: float | None = None,
    affected_date: str | None = None,
    lost_hours_on_date: float = 0.0,
    preferred_start_hour: int = 9,
    default_daily_hours: float = 5.0,
    locked_blocks: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Reorganize remaining study blocks after an unexpected interruption."""
    now = now or datetime.now()
    cap = float(reduced_daily_hours) if reduced_daily_hours and reduced_daily_hours > 0 else float(default_daily_hours)
    blocked_dates: dict[str, float] = {}
    if affected_date and lost_hours_on_date > 0:
        blocked_dates[affected_date] = float(lost_hours_on_date)

    plan = generate_schedule(
        scored_tasks=scored_tasks,
        daily_capacity_hours=cap,
        preferred_start_hour=preferred_start_hour,
        locked_blocks=locked_blocks,
        lost_hours_today=lost_hours_today,
        blocked_dates=blocked_dates,
        now=now,
    )

    summary_parts = [f"Reorganized {len(plan['blocks'])} study blocks after: '{event_description}'."]
    if lost_hours_today > 0:
        summary_parts.append(f"Accounted for {lost_hours_today:g}h lost today.")
    if plan["at_risk_tasks"]:
        summary_parts.append(
            f"{len(plan['at_risk_tasks'])} task(s) now finish near/after deadline and need scope trim or extension."
        )
    elif plan["unscheduled_tasks"]:
        summary_parts.append(
            f"{len(plan['unscheduled_tasks'])} task(s) overflowed the 7-day capacity; consider increasing daily hours."
        )
    else:
        summary_parts.append("All pending tasks fit cleanly within your recovered 7-day schedule.")

    plan["recovery_summary"] = " ".join(summary_parts)
    plan["event_description"] = event_description
    return plan


# ---------------------------------------------------------------------------
# 9. What-If Schedule Simulator
# ---------------------------------------------------------------------------

def simulate_what_if(
    tasks: list[dict[str, Any]],
    productivity_logs: list[dict[str, Any]],
    daily_capacity_hours: float,
    preferred_start_hour: int,
    new_task: dict[str, Any] | None = None,
    modify_task_id: int | None = None,
    new_deadline: str | None = None,
    new_estimated_minutes: int | None = None,
    capacity_delta_hours: float = 0.0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Preview full schedule impact of adding/modifying tasks or shifting study time."""
    now = now or datetime.now()
    baseline_scored = score_all_tasks(tasks, productivity_logs, now=now)
    baseline_plan = generate_schedule(
        baseline_scored,
        daily_capacity_hours=daily_capacity_hours,
        preferred_start_hour=preferred_start_hour,
        now=now,
    )

    # Deep copy tasks for simulation
    sim_tasks = [dict(t) for t in tasks]
    if modify_task_id is not None:
        for t in sim_tasks:
            if t["id"] == modify_task_id:
                if new_deadline:
                    t["deadline"] = new_deadline
                if new_estimated_minutes and new_estimated_minutes > 0:
                    t["estimated_minutes"] = int(new_estimated_minutes)

    if new_task and (new_task.get("title") or "").strip():
        sim_tasks.append(
            {
                "id": -999,
                "title": new_task["title"].strip(),
                "description": new_task.get("description", "Simulated task"),
                "category": new_task.get("category", "Assignment"),
                "course": new_task.get("course", ""),
                "deadline": new_task.get("deadline") or (now + timedelta(days=2)).strftime("%Y-%m-%dT18:00"),
                "importance": new_task.get("importance", "High"),
                "estimated_minutes": int(new_task.get("estimated_minutes") or 90),
                "progress": 0,
                "status": "pending",
                "readiness_notes": True,
                "readiness_docs": True,
                "readiness_materials": True,
                "prerequisite_ids": [],
                "postpone_count": 0,
            }
        )

    sim_capacity = max(1.0, daily_capacity_hours + float(capacity_delta_hours))
    sim_scored = score_all_tasks(sim_tasks, productivity_logs, now=now)
    sim_plan = generate_schedule(
        sim_scored,
        daily_capacity_hours=sim_capacity,
        preferred_start_hour=preferred_start_hour,
        now=now,
    )

    # Aggregate daily hours before vs after
    today = now.date()
    days = [(today + timedelta(days=i)).isoformat() for i in range(7)]
    before_by_day = {d: 0.0 for d in days}
    after_by_day = {d: 0.0 for d in days}
    for b in baseline_plan["blocks"]:
        if b["scheduled_date"] in before_by_day:
            before_by_day[b["scheduled_date"]] += b["duration_minutes"] / 60.0
    for b in sim_plan["blocks"]:
        if b["scheduled_date"] in after_by_day:
            after_by_day[b["scheduled_date"]] += b["duration_minutes"] / 60.0

    verdict = "Feasible"
    if len(sim_plan["at_risk_tasks"]) > len(baseline_plan["at_risk_tasks"]) or len(sim_plan["unscheduled_tasks"]) > len(baseline_plan["unscheduled_tasks"]):
        verdict = "Overloaded / At Risk"
    elif sim_plan["total_scheduled_minutes"] > baseline_plan["total_scheduled_minutes"]:
        verdict = "Increased Load (Manageable)"

    return {
        "verdict": verdict,
        "baseline_total_hours": round(baseline_plan["total_scheduled_minutes"] / 60.0, 2),
        "simulated_total_hours": round(sim_plan["total_scheduled_minutes"] / 60.0, 2),
        "baseline_at_risk_count": len(baseline_plan["at_risk_tasks"]),
        "simulated_at_risk_count": len(sim_plan["at_risk_tasks"]),
        "simulated_at_risk_tasks": sim_plan["at_risk_tasks"],
        "simulated_unscheduled_tasks": sim_plan["unscheduled_tasks"],
        "daily_diff": [
            {
                "date": d,
                "before_hours": round(before_by_day[d], 2),
                "after_hours": round(after_by_day[d], 2),
                "capacity_hours": sim_capacity,
            }
            for d in days
        ],
        "simulated_blocks": sim_plan["blocks"],
    }


# ---------------------------------------------------------------------------
# Dashboard Metrics & Daily AI Recommendations
# ---------------------------------------------------------------------------

def compute_dashboard_summary(
    tasks: list[dict[str, Any]],
    scored_tasks: list[dict[str, Any]],
    delay_logs: list[dict[str, Any]],
    productivity_logs: list[dict[str, Any]],
    profile: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute real, zero-fabrication dashboard metrics, weekly graph, and recommendations."""
    now = now or datetime.now()
    total = len(scored_tasks)
    completed = sum(1 for t in scored_tasks if t["status"] == "completed")
    pending = sum(1 for t in scored_tasks if t["status"] != "completed")
    overdue = sum(1 for t in scored_tasks if t["is_overdue"])

    # Weekly productivity series (last 7 days based on actual completed_at / created_at)
    today = now.date()
    weekly = []
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        d_str = d.isoformat()
        day_completed = 0
        day_minutes = 0
        for t in tasks:
            comp = (t.get("completed_at") or "")[:10]
            if t.get("status") == "completed" and comp == d_str:
                day_completed += 1
                day_minutes += int(t.get("actual_minutes") or t.get("estimated_minutes") or 0)
        weekly.append(
            {
                "date": d_str,
                "label": d.strftime("%a"),
                "completed_tasks": day_completed,
                "study_hours": round(day_minutes / 60.0, 2),
            }
        )

    pending_scored = [t for t in scored_tasks if t["status"] != "completed"]
    todays_priorities = pending_scored[:4]
    upcoming_deadlines = sorted(pending_scored, key=lambda x: x["deadline"])[:6]

    # Dynamic AI recommendations grounded strictly in actual tasks
    recommendations: list[dict[str, Any]] = []
    if total == 0:
        recommendations.append(
            {
                "type": "onboarding",
                "title": "Add your first task or try Demo Mode",
                "detail": "Priority AI computes real scores, dependency chains, and buffer dates once your tasks are added.",
                "action_label": "Add Task",
                "action_target": "tasks",
            }
        )
    else:
        if overdue > 0:
            top_overdue = next(t for t in pending_scored if t["is_overdue"])
            recommendations.append(
                {
                    "type": "urgent",
                    "title": f"Recover overdue task: {top_overdue['title']}",
                    "detail": f"Overdue by {abs(top_overdue['hours_until_deadline'])}h. Spend {top_overdue['remaining_minutes']}m on it before starting lower-urgency items.",
                    "action_label": "Open Recovery Planner",
                    "action_target": "schedule",
                }
            )
        if todays_priorities:
            first = todays_priorities[0]
            if first["readiness"]["blocked_prerequisites"]:
                prereq = first["readiness"]["blocked_prerequisites"][0]
                recommendations.append(
                    {
                        "type": "readiness",
                        "title": f"Unblock '{first['title']}' first",
                        "detail": f"It is waiting on prerequisite '{prereq['title']}' ({prereq['progress']}% done). Finish the prerequisite first.",
                        "action_label": "Inspect Dependencies",
                        "action_target": "lab",
                    }
                )
            else:
                recommendations.append(
                    {
                        "type": "focus",
                        "title": f"Start with '{first['title']}' (Score {first['priority_score']})",
                        "detail": f"AI Confidence {first['confidence']['confidence_pct']}%. Target buffer: {first['buffer']['recommended_target'].replace('T', ' ')}.",
                        "action_label": "Simulate Impact",
                        "action_target": "lab",
                    }
                )

        low_conf = [t for t in pending_scored if t["confidence"]["confidence_pct"] < 70]
        if low_conf:
            recommendations.append(
                {
                    "type": "confidence",
                    "title": f"{len(low_conf)} task(s) missing planning details",
                    "detail": f"'{low_conf[0]['title']}' is missing {', '.join(low_conf[0]['confidence']['missing_info'][:2])}. Adding this raises AI schedule accuracy.",
                    "action_label": "Complete Details",
                    "action_target": "tasks",
                }
            )

        chronic = [t for t in pending_scored if int(t.get("postpone_count") or 0) >= 2]
        if chronic:
            recommendations.append(
                {
                    "type": "delay",
                    "title": f"Break procrastination loop on '{chronic[0]['title']}'",
                    "detail": f"Postponed {chronic[0]['postpone_count']} times. Try a 15-minute starter block or check missing materials.",
                    "action_label": "Delay Analyzer",
                    "action_target": "lab",
                }
            )

    deps = detect_dependencies(tasks)
    prod = predict_productivity_patterns(tasks, productivity_logs)
    conflicts = resolve_priority_conflicts(scored_tasks)
    delays = analyze_delay_patterns(tasks, delay_logs)

    return {
        "counts": {
            "total": total,
            "completed": completed,
            "pending": pending,
            "overdue": overdue,
            "completion_rate": round((completed / total) * 100, 1) if total > 0 else 0.0,
        },
        "todays_priorities": todays_priorities,
        "upcoming_deadlines": upcoming_deadlines,
        "weekly_productivity": weekly,
        "recommendations": recommendations,
        "conflicts_preview": conflicts,
        "dependencies_preview": deps,
        "productivity_preview": prod,
        "delay_preview": delays,
        "demo_mode": bool(profile.get("demo_mode")),
    }


# ---------------------------------------------------------------------------
# AI Assistant Conversational Engine (LLM API + Local Grounded Fallback)
# ---------------------------------------------------------------------------

def _call_external_llm(
    provider: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_message: str,
) -> str | None:
    """Attempt an HTTP call to Gemini or OpenAI-compatible APIs without extra SDK deps."""
    if not api_key:
        return None
    try:
        if provider == "gemini":
            chosen_model = model or "gemini-2.0-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen_model}:generateContent?key={api_key}"
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_message}]}],
                "generationConfig": {"temperature": 0.4, "maxOutputTokens": 650},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=18) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["candidates"][0]["content"]["parts"][0]["text"]

        if provider == "openai":
            chosen_model = model or "gpt-4o-mini"
            url = "https://api.openai.com/v1/chat/completions"
            payload = {
                "model": chosen_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "temperature": 0.4,
                "max_tokens": 650,
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=18) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"]
    except (urllib.error.URLError, KeyError, IndexError, TimeoutError, ValueError):
        return None
    return None


def ai_assistant_reply(
    question: str,
    tasks: list[dict[str, Any]],
    scored_tasks: list[dict[str, Any]],
    delay_logs: list[dict[str, Any]],
    productivity_logs: list[dict[str, Any]],
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Generate personalized, data-grounded AI explanations & recommended actions."""
    pending = [t for t in scored_tasks if t["status"] != "completed"]
    conflicts = resolve_priority_conflicts(scored_tasks)
    deps = detect_dependencies(tasks)
    prod = predict_productivity_patterns(tasks, productivity_logs)
    delays = analyze_delay_patterns(tasks, delay_logs)
    daily_cap = float(profile.get("daily_study_hours") or 5.0)

    context_snapshot = {
        "student_name": profile.get("name", "Student"),
        "daily_study_hours": daily_cap,
        "pending_count": len(pending),
        "overdue_count": sum(1 for t in pending if t["is_overdue"]),
        "top_tasks": [
            {
                "id": t["id"],
                "title": t["title"],
                "course": t.get("course"),
                "importance": t["importance"],
                "deadline": t["deadline"],
                "recommended_target": t["buffer"]["recommended_target"],
                "priority_score": t["priority_score"],
                "remaining_minutes": t["remaining_minutes"],
                "readiness": t["readiness"]["status"],
                "missing_readiness": t["readiness"]["missing_items"],
                "confidence_pct": t["confidence"]["confidence_pct"],
                "postpone_count": t["postpone_count"],
                "reasons": t["priority_reasons"],
            }
            for t in pending[:6]
        ],
        "conflict_verdict": conflicts.get("explanation"),
        "hidden_dependencies": deps["hidden_suggestions"][:3],
        "productivity_multiplier": prod["overall_multiplier"],
    }

    # Check if external LLM API is configured via profile or environment
    provider = profile.get("llm_provider") or "local"
    api_key = (profile.get("llm_api_key") or "").strip()
    model = (profile.get("llm_model") or "").strip()
    if provider == "local":
        if os.environ.get("GEMINI_API_KEY"):
            provider = "gemini"
            api_key = os.environ["GEMINI_API_KEY"]
        elif os.environ.get("OPENAI_API_KEY"):
            provider = "openai"
            api_key = os.environ["OPENAI_API_KEY"]

    if provider in ("gemini", "openai") and api_key:
        sys_prompt = (
            "You are PRIORITY AI, an intelligent personal academic decision-making assistant for college students. "
            "Always base your explanation strictly on the user's real SQLite task context provided below. "
            "Explain *why* in clear, practical terms (deadlines, buffer dates, dependencies, readiness, delay risk, confidence). "
            f"\n\nREAL STUDENT CONTEXT:\n{json.dumps(context_snapshot, indent=2)}"
        )
        llm_text = _call_external_llm(provider, api_key, model, sys_prompt, question)
        if llm_text:
            return {
                "reply": llm_text,
                "engine": f"LLM API ({provider})",
                "suggested_action": _infer_chat_action(question, pending),
            }

    # Deep local Priority AI reasoning engine (grounded in actual tasks)
    q = question.lower()
    if not pending:
        return {
            "reply": (
                f"You currently have no pending tasks in Priority AI ({len(tasks)} total tasks). "
                "Add an assignment, exam prep, or project in Task Management—or turn on Demo Mode in Settings—so I can "
                "rank your priorities, detect dependencies, and build your study schedule."
            ),
            "engine": "Priority AI Decision Engine",
            "suggested_action": {"label": "Go to Task Management", "view": "tasks"},
        }

    actionable = [t for t in pending if not t["readiness"]["blocked_prerequisites"]]
    top = actionable[0] if actionable else pending[0]

    # Intent 1: Postpone / delay impact question
    if any(k in q for k in ("postpone", "delay", "skip", "push back", "what happens if")):
        matched = next((t for t in pending if t["title"].lower() in q or any(w in q for w in _title_tokens(t))), top)
        sim = simulate_decision_impact(scored_tasks, matched["id"], delay_hours=24, daily_capacity_hours=daily_cap)
        lines = [
            f"### Postponement Impact Analysis: **{matched['title']}** (+24h)",
            f"- **Risk Level:** **{sim['risk_level']}**",
            f"- **Official Deadline:** {matched['deadline'].replace('T', ' ')} | **AI Buffer Target:** {matched['buffer']['recommended_target'].replace('T', ' ')}",
            "",
            "**What happens if you postpone it:**",
        ]
        for imp in sim["impacts"]:
            lines.append(f"- {imp}")
        if matched["postpone_count"] >= 1:
            lines.append(
                f"- **Delay Pattern Alert:** You have already postponed this task **{matched['postpone_count']} time(s)**. "
                "Repeated deferrals sharply raise last-minute cramming risk."
            )
        lines.append(
            f"\n**AI Advice:** Instead of postponing the whole task, lock in a **25-minute starter block** today to protect your buffer."
        )
        return {
            "reply": "\n".join(lines),
            "engine": "Priority AI Decision Engine",
            "suggested_action": {"label": "Open Decision Impact Simulator", "view": "lab", "task_id": matched["id"]},
        }

    # Intent 2: Reorganize / lost time / schedule recovery
    if any(k in q for k in ("reorganize", "reschedule", "lost", "emergency", "busy", "schedule", "divide", "study time")):
        plan = generate_schedule(scored_tasks, daily_capacity_hours=daily_cap, preferred_start_hour=int(profile.get("preferred_start_hour") or 9))
        today_iso = datetime.now().date().isoformat()
        today_blocks = [b for b in plan["blocks"] if b["scheduled_date"] == today_iso]
        lines = [
            f"### Personalized Study Time Allocation ({daily_cap:g}h/day capacity)",
        ]
        if today_blocks:
            lines.append("**Recommended focus blocks for today:**")
            for b in today_blocks:
                hr = int(b["start_hour"])
                mn = int((b["start_hour"] - hr) * 60)
                lines.append(f"- **{hr:02d}:{mn:02d}** — **{b['title']}** ({b['duration_minutes']} min, {b['importance']} importance)")
        else:
            lines.append("Today's remaining study window is tight; your next highest-priority blocks start tomorrow morning.")

        if prod["has_history"] and prod["overall_multiplier"] > 1.05:
            lines.append(
                f"\n*Note:* Based on your past {prod['sample_count']} completed tasks, you average **{prod['overall_multiplier']}x** your initial estimates, so I buffered extra minutes into these blocks."
            )
        if plan["at_risk_tasks"]:
            lines.append("\n**Deadline Warning:** " + ", ".join(r["title"] for r in plan["at_risk_tasks"]) + " need attention or extra capacity.")
        lines.append("\nYou can trigger the **Unexpected Event Recovery Planner** or edit any block directly in **Schedule & Recovery**.")
        return {
            "reply": "\n".join(lines),
            "engine": "Priority AI Decision Engine",
            "suggested_action": {"label": "Open Schedule & Recovery", "view": "schedule"},
        }

    # Intent 3: Dependencies / readiness / delays
    if any(k in q for k in ("depend", "ready", "readiness", "missing", "block")):
        blocked = [t for t in pending if t["readiness"]["status"] in ("Blocked", "Partially Ready", "Unprepared")]
        lines = ["### Task Readiness & Dependency Check"]
        if deps["hidden_suggestions"]:
            s = deps["hidden_suggestions"][0]
            lines.append(f"- **Hidden Dependency Detected:** {s['reason']} ({s['confidence']}% confidence).")
        if blocked:
            for b in blocked[:3]:
                lines.append(f"- **{b['title']}** is *{b['readiness']['status']}* ({b['readiness']['score']}%) — missing: {', '.join(b['readiness']['missing_items'])}.")
        else:
            lines.append("- All pending tasks have their required notes, documents, and materials ready.")
        return {
            "reply": "\n".join(lines),
            "engine": "Priority AI Decision Engine",
            "suggested_action": {"label": "Open AI Decision Lab", "view": "lab"},
        }

    # Default / Intent 4: "What should I do first today?" / "Which task immediately?"
    lines = [
        f"### Priority AI Recommendation: Start with **{top['title']}**",
        f"- **Priority Score:** **{top['priority_score']}/100** | **AI Confidence:** {top['confidence']['confidence_pct']}% ({top['confidence']['confidence_level']})",
        f"- **Why this comes first:** {'; '.join(top['priority_reasons']) if top['priority_reasons'] else 'Highest combined urgency and importance.'}",
        f"- **Time Needed:** ~{top['remaining_minutes']} min remaining | **Personal Buffer Target:** {top['buffer']['recommended_target'].replace('T', ' ')}",
        f"- **Readiness:** {top['readiness']['status']} ({top['readiness']['score']}%)",
    ]
    if conflicts.get("has_conflicts") and len(pending) >= 2:
        lines.append(f"\n**Conflict Resolution:** {conflicts['explanation']}")
    if top["confidence"]["missing_info"]:
        lines.append(
            f"\n*Confidence Note:* Adding **{', '.join(top['confidence']['missing_info'])}** will sharpen this recommendation."
        )
    if delays["task_interventions"]:
        di = delays["task_interventions"][0]
        if di["task_id"] == top["id"]:
            lines.append(f"\n**Habit Tip:** {di['recommended_fix']}")

    return {
        "reply": "\n".join(lines),
        "engine": "Priority AI Decision Engine",
        "suggested_action": {"label": "Open AI Decision Lab", "view": "lab"},
    }


def _infer_chat_action(question: str, pending: list[dict[str, Any]]) -> dict[str, Any] | None:
    q = question.lower()
    if any(k in q for k in ("schedule", "reorganize", "divide", "time")):
        return {"label": "Open Schedule & Recovery", "view": "schedule"}
    if pending:
        return {"label": "Open AI Decision Lab", "view": "lab"}
    return None
