"""The four memory strategies. What the model "remembers" is only what we put back in the prompt."""
from __future__ import annotations

import json
from typing import Any, Dict, List

MODES = {
    "none": "None (current state only)",
    "sliding_window": "Sliding window (last 5 steps)",
    "full_history": "Full history",
    "structured_json": "Structured JSON state",
}
WINDOW = 5
MAX_RESULT_CHARS = 600


def _line(entry: Dict[str, Any]) -> str:
    result = entry["result"]
    if len(result) > MAX_RESULT_CHARS:
        result = result[:MAX_RESULT_CHARS] + "..."
    return f"{entry['n']}. {entry['call']} -> {result}"


class Memory:
    def __init__(self, mode: str, goal: str, window: int = WINDOW):
        if mode not in MODES:
            raise ValueError(f"Unknown memory mode: {mode}")
        self.mode = mode
        self.window = window
        self.entries: List[Dict[str, Any]] = []
        self.structured: Dict[str, Any] = {"goal": goal, "key_facts": {}, "recent_errors": []}

    def add(self, n: int, call: str, result: str, ok: bool, facts: Dict[str, str]) -> None:
        self.entries.append({"n": n, "call": call, "result": result, "ok": ok})
        self.structured["key_facts"].update(facts)
        if not ok:
            self.structured["recent_errors"] = (self.structured["recent_errors"] + [f"{call}: {result[:200]}"])[-3:]

    def render(self, observation: str) -> str:
        """Text of the user message sent at the next step."""
        parts: List[str] = []
        last = self.entries[-1:]
        if self.mode == "sliding_window" and self.entries:
            parts.append(f"Your last {min(self.window, len(self.entries))} steps:\n"
                         + "\n".join(_line(e) for e in self.entries[-self.window:]))
        elif self.mode == "full_history" and self.entries:
            parts.append("All your previous steps:\n" + "\n".join(_line(e) for e in self.entries))
        elif self.mode == "structured_json":
            parts.append("Your memory (JSON):\n" + json.dumps(self.structured, ensure_ascii=False, indent=1))
        if self.mode in ("none", "structured_json") and last:
            # The result of the last tool call is part of the current state, otherwise reading tools are useless.
            parts.append("Last action and result:\n" + _line(last[0]))
        parts.append("Current state:\n" + observation)
        parts.append("Choose your next action: call exactly one tool.")
        return "\n\n".join(parts)
