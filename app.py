"""Agent Arena - "Can a Small Model Be an Agent?"

Start it with start_mac.command or start_windows.bat, or:
    uvicorn app:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import json
import os
import threading
import time
import webbrowser
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core import llm_client, run_store
from core.agent_loop import Session
from core.memory import MODES
from envs import ENVIRONMENTS, make_env
from envs.base import LEVELS

STATIC = Path(__file__).resolve().parent / "static"
MAX_SESSIONS = 30
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

app = FastAPI(title="Agent Arena", version="1.0")
# Only this computer may talk to the server (protects against rebinding tricks from web pages).
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
sessions: "OrderedDict[str, Session]" = OrderedDict()


class StartRequest(BaseModel):
    environment: str = "warehouse_robot"
    scenario: str = "easy"
    tool_level: str = "V1"
    memory: str = "sliding_window"
    guardrails: Dict[str, bool] = Field(default_factory=dict)
    provider: str = "lmstudio"
    model: str = ""
    temperature: float = Field(0.2, ge=0, le=2)
    max_tokens: int = Field(512, ge=16, le=8192)
    max_steps: Optional[int] = Field(None, ge=1, le=400)
    system_prompt: str = Field("", max_length=8000)
    seed: int = 42
    team: str = Field("", max_length=60)


def get_session(session_id: str) -> Session:
    if session_id not in sessions:
        raise HTTPException(404, "This session no longer exists. Press Reset.")
    return sessions[session_id]


def add_session(config: Dict[str, Any]) -> Session:
    try:
        session = Session(config)
    except ValueError as error:
        raise HTTPException(422, str(error))
    sessions[session.id] = session
    while len(sessions) > MAX_SESSIONS:
        sessions.popitem(last=False)
    return session


def do_step(session: Session):
    try:
        return session.step()
    except llm_client.LLMError as error:
        raise HTTPException(502, str(error))


@app.get("/")
def index():
    # No inline or remote scripts: text coming from an imported run file can never execute.
    policy = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:"
    return FileResponse(STATIC / "index.html",
                        headers={"Cache-Control": "no-store", "Content-Security-Policy": policy})


@app.get("/api/meta")
def meta():
    """Everything the interface needs to build its menus."""
    environments = []
    for env_id, cls in ENVIRONMENTS.items():
        first = next(iter(cls.scenarios))
        tools = {level: [t["name"] for t in make_env(env_id, first, level).tool_specs()] for level in LEVELS}
        previews = {s: make_env(env_id, s).state() for s in cls.scenarios}
        environments.append({"id": env_id, "title": cls.title, "goal": cls.goal, "scenarios": cls.scenarios,
                             "guardrails": cls.guardrail_specs, "default_prompt": cls.default_prompt,
                             "max_steps": cls.default_max_steps, "tools": tools, "previews": previews})
    return {"environments": environments, "memory_modes": MODES,
            "providers": {k: v["label"] for k, v in llm_client.PROVIDERS.items()}}


@app.get("/api/llm/status")
def llm_status(provider: str = "lmstudio"):
    try:
        return llm_client.status(provider)
    except ValueError as error:
        raise HTTPException(422, str(error))


@app.post("/api/session/start")
def start(request: StartRequest):
    data = request.model_dump() if hasattr(request, "model_dump") else request.dict()
    return add_session(data).snapshot()


@app.get("/api/session/{session_id}")
def session_state(session_id: str):
    session = get_session(session_id)
    return dict(session.snapshot(), steps=session.steps)


@app.post("/api/session/{session_id}/step")
def step(session_id: str):
    session = get_session(session_id)
    record = do_step(session)
    return dict(session.snapshot(), step=record)


@app.post("/api/session/{session_id}/run")
def run(session_id: str):
    """Run to the end in one call. The interface uses /step so that Pause works."""
    session = get_session(session_id)
    while not session.done:
        do_step(session)
    return dict(session.snapshot(), steps=session.steps)


@app.post("/api/session/{session_id}/reset")
def reset(session_id: str):
    old = get_session(session_id)
    sessions.pop(session_id, None)
    return add_session(old.config).snapshot()


@app.get("/api/session/{session_id}/export")
def export_session(session_id: str):
    session = get_session(session_id)
    with session.lock:
        run = session.export()
        run_store.save(run)
    return run


@app.get("/api/runs")
def runs():
    return run_store.list_runs()


@app.get("/api/runs/{run_id}")
def one_run(run_id: str):
    try:
        data = run_store.load(run_id)
    except ValueError as error:
        raise HTTPException(422, str(error))
    if data is None:
        raise HTTPException(404, "Run not found")
    return data


@app.post("/api/runs/import")
async def import_run(request: Request):
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File too large")
    try:
        data = run_store.validate(json.loads(bytes(body)))
        summary = run_store.summary(data)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise HTTPException(422, str(error) or "Invalid run file")
    existing = run_store.load(data["id"])
    if existing is not None and existing != data:
        data = dict(data, id=run_store.new_id())  # never overwrite a different run
        summary["id"] = data["id"]
    run_store.save(data)
    return summary


@app.get("/api/compare")
def compare(a: str, b: str):
    return run_store.compare(one_run(a), one_run(b))


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _open_browser_when_ready(url: str) -> None:
    import httpx
    for _ in range(60):
        try:
            httpx.get(url, timeout=1, trust_env=False)
            webbrowser.open(url)
            return
        except httpx.HTTPError:
            time.sleep(0.5)


if os.environ.get("ARENA_OPEN_BROWSER"):
    url = os.environ["ARENA_OPEN_BROWSER"]
    threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()
