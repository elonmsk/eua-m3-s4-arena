"""The agent loop: observe -> ask the model -> run one tool in Python -> remember."""
from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any, Dict, Optional

from envs import make_env
from envs.base import ToolResult

from . import llm_client, run_store
from .demo_agent import DemoAgent
from .memory import Memory

CALL_FORMAT = ('Act by calling exactly one tool. If you cannot use tool calling, answer with JSON only: '
               '{"tool": "name", "arguments": {...}}')


def format_call(name: str, args: Dict[str, Any]) -> str:
    return f"{name}({', '.join(f'{k}={json.dumps(v)}' for k, v in args.items())})"


class Session:
    def __init__(self, config: Dict[str, Any]):
        self.config = dict(config)
        self.env = make_env(config["environment"], config["scenario"], config["tool_level"],
                            config.get("guardrails"), config.get("seed", 42))
        if config["provider"] not in llm_client.PROVIDERS:
            raise ValueError(f"Unknown provider: {config['provider']}")
        if config["provider"] == "demo":
            self.config["model"] = "scripted-demo"
        elif not self.config.get("model"):
            self.config["model"] = llm_client.PROVIDERS[config["provider"]]["default_model"]
        self.config["guardrails"] = self.env.guardrails
        if not (self.config.get("system_prompt") or "").strip():
            self.config["system_prompt"] = self.env.default_prompt
        self.config["max_steps"] = int(self.config.get("max_steps") or self.env.default_max_steps[self.env.scenario])
        self.memory = Memory(self.config.get("memory", "sliding_window"), self.env.goal)
        self.demo = DemoAgent() if config["provider"] == "demo" else None
        self.id = run_store.new_id()
        self.created_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self.steps = []
        self.tokens = 0
        self.errors = 0
        self.stop_reason: Optional[str] = None
        self.lock = threading.Lock()

    @property
    def done(self) -> bool:
        return self.stop_reason is not None

    @property
    def step_cap(self) -> int:
        limited = self.env.guardrails.get("max_steps", True)  # environments without the toggle always cap
        return min(self.config["max_steps"], self.env.hard_step_cap) if limited else self.env.hard_step_cap

    def system_message(self) -> str:
        tools = ", ".join(f"{t['name']}({', '.join(t['parameters']['properties'])})" for t in self.env.tool_specs())
        hint = self.env.level_hints.get(self.env.tool_level, "")
        return f"{self.config['system_prompt']}\n\n{hint}\nTools: {tools}\n{CALL_FORMAT}"

    def score(self) -> Dict[str, Any]:
        return self.env.score(len(self.steps), self.errors, self.tokens)

    def step(self) -> Optional[Dict[str, Any]]:
        """Run one step. Raises LLMError (nothing changes) if the model server fails."""
        with self.lock:
            if self.done:
                return None
            tools = self.env.tool_specs()
            messages = [{"role": "system", "content": self.system_message()},
                        {"role": "user", "content": self.memory.render(self.env.observation())}]
            if self.demo:
                last = self._last_result()
                name, args = self.demo.act(self.env, last)
                content = json.dumps({"tool": name, "arguments": args})
                prompt_tokens = (sum(len(m["content"]) for m in messages) + len(json.dumps(tools))) // 4
                completion = len(content) // 4
                reply = {"content": content, "tool_call": (name, args), "source": "demo", "latency_ms": 0,
                         "tokens": {"prompt": prompt_tokens, "completion": completion,
                                    "total": prompt_tokens + completion}}
            else:
                reply = llm_client.chat(self.config["provider"], self.config["model"], messages, tools,
                                        self.config.get("temperature", 0.2), self.config.get("max_tokens", 512))
            n = len(self.steps) + 1
            day = getattr(self.env, "day", None)
            if reply["tool_call"]:
                name, args = reply["tool_call"]
                result = self.env.call(name, args)
                call_text = format_call(name, args)
            else:
                name, args, call_text = None, {}, "(no tool call)"
                result = self._no_call(reply["content"])
            self.tokens += reply["tokens"]["total"]
            if result.invalid or result.blocked:
                self.errors += 1
            self.memory.add(n, call_text, result.message, result.ok,
                            self.env.facts(name, result) if name else {})
            record = {
                "n": n, "day": day, "prompt": messages,
                "tool_call": {"name": name, "arguments": args, "text": call_text, "source": reply["source"]},
                "raw_output": reply["content"][:4000], "result": result.to_dict(), "tokens": reply["tokens"],
                "latency_ms": reply["latency_ms"],
            }
            self.steps.append(record)
            if self.env.done:
                self.stop_reason = "environment_finished"
            elif n >= self.step_cap:
                self.stop_reason = "max_steps"
            record["score_after"] = self.score()["total"]
            if self.done:
                run_store.save(self.export())
            return record

    def _no_call(self, content: str):
        hint = "" if content else " The answer was empty: raise Max tokens or turn thinking off."
        result = ToolResult(False, "No valid tool call found in the model answer." + hint, invalid=True)
        self.env.unreadable_answer()
        return result

    def _last_result(self) -> Optional[Dict[str, Any]]:
        if not self.steps:
            return None
        step = self.steps[-1]
        return dict(step["result"], tool=step["tool_call"]["name"], arguments=step["tool_call"]["arguments"])

    def status(self) -> str:
        if not self.done:
            return "in_progress"
        return "completed" if self.stop_reason == "environment_finished" else "stopped_at_step_limit"

    def export(self) -> Dict[str, Any]:
        return {
            "format": run_store.FORMAT, "id": self.id, "created_at": self.created_at, "config": self.config,
            "status": self.status(), "outcome": self.env.outcome, "score": self.score(),
            "totals": {"steps": len(self.steps), "tokens": self.tokens, "errors": self.errors},
            "final_state": self.env.state(), "steps": self.steps,
        }

    def snapshot(self) -> Dict[str, Any]:
        return {
            "session_id": self.id, "config": self.config, "state": self.env.state(), "done": self.done,
            "stop_reason": self.stop_reason, "outcome": self.env.outcome, "score": self.score(),
            "totals": {"steps": len(self.steps), "tokens": self.tokens, "errors": self.errors},
            "step_cap": self.step_cap,
        }
