"""LLM providers (LM Studio, Ollama, Demo) and a forgiving tool-call parser."""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError, BadRequestError, OpenAI

PREFERRED_MODELS = ("qwen3.5-2b", "qwen3.5:2b", "qwen/qwen3.5-2b")

PROVIDERS = {
    "lmstudio": {"label": "LM Studio", "env": "LMSTUDIO_BASE_URL", "url": "http://localhost:1234/v1",
                 "default_model": "qwen/qwen3.5-2b"},
    "ollama": {"label": "Ollama", "env": "OLLAMA_BASE_URL", "url": "http://localhost:11434/v1",
               "default_model": "qwen3.5:2b"},
    "demo": {"label": "Demo (No LLM required)", "env": "", "url": "", "default_model": "scripted-demo"},
}


class LLMError(Exception):
    """The model server could not answer. The step is not counted."""


def base_url(provider: str) -> str:
    info = PROVIDERS[provider]
    return os.environ.get(info["env"], info["url"]).rstrip("/")


def pick_default(models: List[str]) -> Optional[str]:
    for wanted in PREFERRED_MODELS:
        for model in models:
            if wanted in model.lower():
                return model
    return models[0] if models else None


def status(provider: str) -> Dict[str, Any]:
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider: {provider}")
    info = PROVIDERS[provider]
    if provider == "demo":
        return {"provider": provider, "label": info["label"], "online": True, "models": ["scripted-demo"],
                "default_model": "scripted-demo", "message": "Scripted agent, no language model is used."}
    url = base_url(provider)
    try:
        response = httpx.get(url + "/models", timeout=2.5, trust_env=False)
        response.raise_for_status()
        models = [m["id"] for m in response.json().get("data", []) if "embed" not in m["id"].lower()]
    except Exception:  # any failure means "not reachable" for the student
        return {"provider": provider, "label": info["label"], "online": False, "models": [],
                "default_model": info["default_model"], "url": url,
                "message": f"{info['label']} is not reachable at {url}. Start its local server, or use Demo."}
    message = f"Connected to {url}" if models else "Server is up but no model is available."
    return {"provider": provider, "label": info["label"], "online": bool(models), "models": models,
            "default_model": pick_default(models) or info["default_model"], "url": url, "message": message}


# --- tool-call parsing ---------------------------------------------------------

def _from_object(obj: Any, names) -> Optional[Tuple[str, Dict[str, Any]]]:
    if isinstance(obj, list):
        obj = obj[0] if obj else None
    if not isinstance(obj, dict):
        return None
    if isinstance(obj.get("tool_calls"), list):
        return _from_object(obj["tool_calls"], names)
    if isinstance(obj.get("function"), dict):
        obj = obj["function"]
    name = obj.get("tool") or obj.get("name") or obj.get("function") or obj.get("action")
    if not isinstance(name, str):
        return None
    name = name.strip().split("(")[0]
    args = next((obj[k] for k in ("arguments", "args", "parameters") if k in obj), None)
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except ValueError:
            return None
    if args is None:  # flat form: {"tool": "move", "direction": "up"}
        args = {k: v for k, v in obj.items() if k not in ("tool", "name", "function", "action")}
    if names and name not in names and not any(k in obj for k in ("tool", "arguments")):
        return None  # a random JSON object, not a tool call
    return (name, args) if isinstance(args, dict) else None


def parse_tool_call(text: Optional[str], names=()) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Find a tool call written as text. Accepts raw JSON, fenced JSON and Qwen <tool_call> blocks."""
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", " ", text, flags=re.S)
    xml = re.search(r"<function=([\w.-]+)>(.*?)(?:</function>|$)", text, flags=re.S)
    if xml:
        args = {k: v.strip() for k, v in re.findall(r"<parameter=([\w.-]+)>(.*?)</parameter>", xml.group(2), re.S)}
        return xml.group(1), args
    decoder = json.JSONDecoder()
    index = 0
    while True:
        starts = [i for i in (text.find("{", index), text.find("[", index)) if i >= 0]
        if not starts:
            return None
        start = min(starts)
        try:
            obj, end = decoder.raw_decode(text, start)
        except (ValueError, RecursionError):
            index = start + 1
            continue
        found = _from_object(obj, names)
        if found:
            return found
        index = end


# --- chat completion -----------------------------------------------------------

def chat(provider: str, model: str, messages: List[Dict[str, str]], tools: List[Dict[str, Any]],
         temperature: float, max_tokens: int) -> Dict[str, Any]:
    """One completion. Returns {content, tool_call, source, tokens, latency_ms}."""
    client = OpenAI(base_url=base_url(provider), api_key="local-no-key", timeout=180, max_retries=0,
                    http_client=httpx.Client(trust_env=False, timeout=180))
    request: Dict[str, Any] = {
        "model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens,
        "tools": [{"type": "function", "function": spec} for spec in tools],
    }
    if "qwen3" in model.lower():
        # Turn "thinking" off: small models would spend the whole token budget before acting.
        request["extra_body"] = {"reasoning_effort": "none"}
    started = time.time()
    try:
        try:
            response = client.chat.completions.create(**request)
        except BadRequestError as error:
            if "extra_body" not in request or "reasoning" not in str(error).lower():
                raise
            del request["extra_body"]
            response = client.chat.completions.create(**request)
    except APITimeoutError as error:
        raise LLMError("The model took more than 3 minutes to answer. Try a smaller model.") from error
    except APIConnectionError as error:
        raise LLMError(f"Cannot reach {PROVIDERS[provider]['label']} at {base_url(provider)}. "
                       "Is the local server running?") from error
    except APIStatusError as error:
        raise LLMError(f"{PROVIDERS[provider]['label']} refused the request: {str(error)[:300]}") from error
    finally:
        client.close()
    if not response.choices:
        raise LLMError("The model server returned an empty answer.")

    message = response.choices[0].message
    content = message.content or ""
    call, source = None, None
    names = [spec["name"] for spec in tools]
    if message.tool_calls:
        function = message.tool_calls[0].function
        raw = function.arguments or "{}"
        try:
            args = json.loads(raw)
        except ValueError:
            args = None
        if isinstance(args, dict):
            call, source = (function.name, args), "native"
        else:
            content = content or f"{function.name} with unreadable arguments: {raw[:300]}"
    if call is None:
        call = parse_tool_call(content, names)
        source = "text" if call else None
    usage = response.usage
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0
    return {"content": content, "tool_call": call, "source": source,
            "tokens": {"prompt": prompt_tokens, "completion": completion_tokens,
                       "total": prompt_tokens + completion_tokens},
            "latency_ms": int((time.time() - started) * 1000)}
