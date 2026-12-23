"""Runs are plain JSON files in runs/, easy to share, compare and hand in."""
from __future__ import annotations

import json
import math
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

RUNS_DIR = Path(os.environ.get("ARENA_RUNS_DIR") or Path(__file__).resolve().parent.parent / "runs")
FORMAT = "agent-arena-run/1"
ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
MAX_STEPS_IN_FILE = 1000


def new_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def _path(run_id: str) -> Path:
    if not ID_PATTERN.match(run_id or ""):
        raise ValueError("Invalid run id")
    return RUNS_DIR / f"{run_id}.json"


def validate(run: Any) -> Dict[str, Any]:
    """Check an imported file before it reaches the interface."""
    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    if not isinstance(run, dict) or run.get("format") != FORMAT:
        raise ValueError("This file is not an Agent Arena run export.")
    if not isinstance(run.get("id"), str) or not ID_PATTERN.match(run["id"]):
        raise ValueError("The run id is missing or invalid.")
    config, score, totals, steps = (run.get(k) for k in ("config", "score", "totals", "steps"))
    if not all(isinstance(v, dict) for v in (config, score, totals)) or not isinstance(steps, list):
        raise ValueError("The run file is incomplete.")
    if len(steps) > MAX_STEPS_IN_FILE or not all(isinstance(s, dict) for s in steps):
        raise ValueError("The run steps are invalid.")
    for step in steps:
        call, result = step.get("tool_call"), step.get("result")
        if not (isinstance(call, dict) and isinstance(call.get("text"), str) and isinstance(result, dict)
                and isinstance(result.get("message"), str) and isinstance(step.get("tokens"), dict)
                and isinstance(step.get("prompt"), list) and all(isinstance(m, dict) for m in step["prompt"])
                and number(step.get("n")) and (step.get("day") is None or number(step["day"]))):
            raise ValueError("The run steps are invalid.")
    if not isinstance(run.get("final_state"), dict) or not isinstance(run.get("created_at"), str):
        raise ValueError("The run file is incomplete.")
    for key in ("mission", "efficiency", "reliability", "total"):
        if not number(score.get(key)) or not 0 <= score[key] <= 100:
            raise ValueError(f"Invalid score field: {key}")
    for key in ("steps", "tokens", "errors"):
        if not number(totals.get(key)):
            raise ValueError(f"Invalid total: {key}")
    for key in ("environment", "scenario", "tool_level", "model"):
        if not isinstance(config.get(key), str):
            raise ValueError(f"Missing configuration field: {key}")
    return run


def save(run: Dict[str, Any]) -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = _path(run["id"])
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(path)
    return path


def load(run_id: str) -> Optional[Dict[str, Any]]:
    path = _path(run_id)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def summary(run: Dict[str, Any]) -> Dict[str, Any]:
    config = run["config"]
    return {
        "id": run["id"], "created_at": run.get("created_at", ""), "team": config.get("team", ""),
        "environment": config["environment"], "scenario": config["scenario"], "tool_level": config["tool_level"],
        "model": config["model"], "provider": config.get("provider", ""), "memory": config.get("memory", ""),
        "guardrails": [k for k, on in (config.get("guardrails") or {}).items() if on],
        "seed": config.get("seed"), "status": run.get("status", ""), "outcome": run.get("outcome"),
        "score": {k: run["score"][k] for k in ("mission", "efficiency", "reliability", "total")},
        "totals": {k: run["totals"][k] for k in ("steps", "tokens", "errors")},
    }


def list_runs() -> List[Dict[str, Any]]:
    runs = []
    for path in RUNS_DIR.glob("*.json"):
        try:
            runs.append(summary(validate(json.loads(path.read_text(encoding="utf-8")))))
        except (ValueError, OSError, KeyError, TypeError, AttributeError):
            continue  # ignore damaged or foreign files
    return sorted(runs, key=lambda r: (r["created_at"], r["id"]), reverse=True)


def compare(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    delta = {k: round(b["score"][k] - a["score"][k], 1) for k in ("mission", "efficiency", "reliability", "total")}
    delta.update({k: b["totals"][k] - a["totals"][k] for k in ("steps", "tokens", "errors")})
    same_world = all(a["config"].get(k) == b["config"].get(k) for k in ("environment", "scenario", "seed"))
    return {"a": a, "b": b, "delta": delta, "same_world": same_world}
