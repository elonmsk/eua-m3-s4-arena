"""Common interface of every simulated environment.

An environment owns the world state. The language model never changes the world
directly: it asks for a tool, and Python decides what really happens.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

LEVELS = ("V1", "V2", "V3")


@dataclass
class ToolResult:
    ok: bool
    message: str
    invalid: bool = False  # impossible or malformed action
    blocked: bool = False  # refused by a Python guardrail
    guardrail: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def tool(name: str, description: str, **params: str) -> Dict[str, Any]:
    """Build a tool description. Parameter types: 'str', 'int', 'number' or a list of choices."""
    properties = {}
    for key, kind in params.items():
        if isinstance(kind, list):
            properties[key] = {"type": "string", "enum": kind}
        else:
            properties[key] = {"type": {"str": "string", "int": "integer", "number": "number"}[kind]}
    return {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(params)},
    }


class Environment:
    id = ""
    title = ""
    scenarios: Dict[str, str] = {}
    guardrail_specs: Dict[str, str] = {}
    default_max_steps: Dict[str, int] = {}
    hard_step_cap = 400
    goal = ""
    default_prompt = ""
    level_hints: Dict[str, str] = {}  # one line added to the system prompt, about the tools of the level

    def __init__(self, scenario: str, tool_level: str = "V1", guardrails=None, seed: int = 42):
        if scenario not in self.scenarios:
            raise ValueError(f"Unknown scenario for {self.id}: {scenario}")
        if tool_level not in LEVELS:
            raise ValueError(f"Unknown tool level: {tool_level}")
        self.scenario = scenario
        self.tool_level = tool_level
        self.guardrails = {k: bool((guardrails or {}).get(k, False)) for k in self.guardrail_specs}
        self.seed = seed
        self.done = False
        self.outcome: Optional[str] = None  # "success" or "failed"

    # --- implemented by each environment ---------------------------------
    def tool_specs(self) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def execute(self, name: str, args: Dict[str, Any]) -> ToolResult:
        raise NotImplementedError

    def guard(self, name: str, args: Dict[str, Any]) -> Optional[ToolResult]:
        """Return a blocking ToolResult when an active guardrail refuses the action."""
        return None

    def observation(self) -> str:
        raise NotImplementedError

    def state(self) -> Dict[str, Any]:
        raise NotImplementedError

    def score(self, steps: int, invalid: int, tokens: int) -> Dict[str, Any]:
        raise NotImplementedError

    def facts(self, name: str, result: ToolResult) -> Dict[str, str]:
        """Facts worth remembering after a tool call (used by the structured JSON memory)."""
        return {}

    def after_call(self, name: str, args: Dict[str, Any], result: ToolResult) -> None:
        pass

    def unreadable_answer(self) -> None:
        """Called when the model answered without any tool call."""

    # --- shared tool dispatch --------------------------------------------
    def call(self, name: str, args: Optional[Dict[str, Any]] = None) -> ToolResult:
        if self.done:
            return ToolResult(False, "The simulation is over.", invalid=True)
        specs = {spec["name"]: spec for spec in self.tool_specs()}
        if name not in specs:
            result = ToolResult(False, f"Unknown tool '{name}' at level {self.tool_level}. "
                                       f"Available: {', '.join(specs)}.", invalid=True)
            self.after_call(name, {}, result)
            return result
        clean, error = self._coerce(specs[name], args if isinstance(args, dict) else {})
        if error:
            result = ToolResult(False, error, invalid=True)
        else:
            result = self.guard(name, clean) or self.execute(name, clean)
        self.after_call(name, clean, result)
        return result

    @staticmethod
    def _coerce(spec, args):
        """Small models often send numbers as strings: convert them, reject the rest."""
        clean = {}
        for key, schema in spec["parameters"]["properties"].items():
            if key not in args or args[key] is None:
                return {}, f"Missing argument '{key}' for {spec['name']}."
            value = args[key]
            try:
                if schema["type"] == "integer":
                    number = float(value)
                    if isinstance(value, bool) or number != int(number):
                        raise ValueError
                    value = int(number)
                elif schema["type"] == "number":
                    if isinstance(value, bool):
                        raise ValueError
                    value = float(str(value).replace("$", "").replace(",", ""))
                    if value != value or value in (float("inf"), float("-inf")):
                        raise ValueError
                else:
                    value = str(value).strip()
                    if "enum" in schema:
                        match = [c for c in schema["enum"] if c.lower() == value.lower()]
                        if not match:
                            return {}, f"'{key}' must be one of: {', '.join(schema['enum'])}."
                        value = match[0]
            except (TypeError, ValueError, OverflowError):
                return {}, f"Argument '{key}' of {spec['name']} has an invalid value: {args[key]!r}."
            clean[key] = value
        return clean, None
