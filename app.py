"""FastAPI entrypoint for PRIORITY AI.

Delegates all business logic to `handlers.py`. If `fastapi`/`uvicorn` are
not installed in the current environment, use `python server.py` directly.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import database as db
import handlers

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="PRIORITY AI – Intelligent Personal Decision & Task Prioritization System",
    version="1.0.0",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except handlers.APIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@app.get("/")
def serve_home() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend assets not found.")
    return FileResponse(str(index_path))


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return handlers.health()


@app.get("/api/dashboard")
def get_dashboard() -> dict[str, Any]:
    return _call(handlers.get_dashboard)


@app.get("/api/tasks")
def list_tasks(
    status: str | None = Query(default=None),
    importance: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> dict[str, Any]:
    return _call(handlers.list_tasks, status=status, importance=importance, search=search)


@app.post("/api/tasks")
def create_task(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.create_task, payload)


@app.put("/api/tasks/{task_id}")
def update_task(task_id: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.update_task, task_id, payload)


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int) -> dict[str, str]:
    return _call(handlers.delete_task, task_id)


@app.post("/api/tasks/{task_id}/complete")
def complete_task(task_id: int, payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    return _call(handlers.complete_task, task_id, payload)


@app.post("/api/tasks/{task_id}/postpone")
def postpone_task(task_id: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.postpone_task, task_id, payload)


@app.get("/api/intelligence/overview")
def get_intelligence_overview() -> dict[str, Any]:
    return _call(handlers.get_intelligence_overview)


@app.post("/api/intelligence/impact")
def simulate_impact(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.simulate_impact, payload)


@app.post("/api/intelligence/dependencies/link")
def link_dependency(payload: dict[str, Any] = Body(...)) -> dict[str, str]:
    return _call(handlers.link_dependency, payload)


@app.post("/api/intelligence/conflicts")
def resolve_conflicts(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    return _call(handlers.resolve_conflicts, payload)


@app.get("/api/schedule")
def get_schedule() -> dict[str, Any]:
    return _call(handlers.get_schedule)


@app.post("/api/schedule/generate")
def generate_and_save_schedule() -> dict[str, Any]:
    return _call(handlers.generate_and_save_schedule)


@app.post("/api/schedule/blocks")
def add_schedule_block(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.add_schedule_block, payload)


@app.put("/api/schedule/blocks/{block_id}")
def update_schedule_block(block_id: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.update_schedule_block, block_id, payload)


@app.delete("/api/schedule/blocks/{block_id}")
def delete_schedule_block(block_id: int) -> dict[str, str]:
    return _call(handlers.delete_schedule_block, block_id)


@app.post("/api/schedule/recover")
def recover_unexpected_event(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.recover_unexpected_event, payload)


@app.post("/api/schedule/what-if")
def run_what_if(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.run_what_if, payload)


@app.get("/api/chat")
def get_chat_history() -> dict[str, Any]:
    return _call(handlers.get_chat_history)


@app.post("/api/chat")
def send_chat(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.send_chat, payload)


@app.delete("/api/chat")
def clear_chat() -> dict[str, str]:
    return _call(handlers.clear_chat)


@app.get("/api/profile")
def read_profile() -> dict[str, Any]:
    return _call(handlers.read_profile)


@app.put("/api/profile")
def update_profile(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _call(handlers.update_profile, payload)


@app.post("/api/demo/load")
def enable_demo_mode() -> dict[str, Any]:
    return _call(handlers.enable_demo_mode)


@app.post("/api/demo/clear")
def disable_demo_mode() -> dict[str, str]:
    return _call(handlers.disable_demo_mode)


@app.post("/api/reset")
def reset_workspace() -> dict[str, str]:
    return _call(handlers.reset_workspace)
