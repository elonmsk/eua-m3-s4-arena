import json

import pytest

from conftest import demo_config, play
from core import llm_client, run_store
from core.agent_loop import Session
from core.llm_client import parse_tool_call, pick_default
from core.memory import Memory

NAMES = ("move", "observe", "order_stock")


@pytest.mark.parametrize("text", [
    '{"tool": "move", "arguments": {"direction": "up"}}',
    'I will go up.\n```json\n{"tool": "move", "arguments": {"direction": "up"}}\n```',
    '<tool_call>\n{"name": "move", "arguments": {"direction": "up"}}\n</tool_call>',
    '<tool_call>\n<function=move>\n<parameter=direction>\nup\n</parameter>\n</function>\n</tool_call>',
    '<think>{"tool": "observe"}</think> {"tool": "move", "arguments": "{\\"direction\\": \\"up\\"}"}',
    'Plan {not json} then {"name": "move", "parameters": {"direction": "up"}} ok',
    '[{"function": {"name": "move", "arguments": {"direction": "up"}}}]',
    '{"tool": "move", "direction": "up"}',
])
def test_text_tool_call_formats(text):
    assert parse_tool_call(text, NAMES) == ("move", {"direction": "up"})


@pytest.mark.parametrize("text", ["", None, "I think I should move up.", '{"direction": "up"}', "{broken",
                                  '{"name": "Alice", "age": 3}'])
def test_text_without_tool_call(text):
    assert parse_tool_call(text, NAMES) is None


def test_default_model_prefers_the_small_one():
    assert pick_default(["qwen/qwen3.8-27b", "qwen/qwen3.5-2b"]) == "qwen/qwen3.5-2b"
    assert pick_default(["other"]) == "other" and pick_default([]) is None


def filled(mode, steps=8):
    memory = Memory(mode, "Deliver")
    for n in range(1, steps + 1):
        memory.add(n, f"call_{n}()", f"result_{n}", n != 7, {"position": f"p{n}"})
    return memory


def test_memory_none_keeps_only_the_last_result():
    text = filled("none").render("STATE")
    assert "call_8()" in text and "call_7()" not in text and "STATE" in text


def test_memory_sliding_window_keeps_five_steps():
    text = filled("sliding_window").render("STATE")
    assert "call_4()" in text and "call_8()" in text and "call_3()" not in text


def test_memory_full_history():
    text = filled("full_history").render("STATE")
    assert all(f"call_{n}()" in text for n in range(1, 9))


def test_memory_structured_json():
    memory = filled("structured_json")
    block = memory.render("STATE").split("Your memory (JSON):\n")[1].split("\n\nLast action")[0]
    data = json.loads(block)
    assert data["goal"] == "Deliver" and data["key_facts"]["position"] == "p8"
    assert data["recent_errors"] == ["call_7(): result_7"]
    with pytest.raises(ValueError):
        Memory("telepathy", "x")


@pytest.mark.parametrize("mode", ["none", "sliding_window", "full_history", "structured_json"])
def test_every_memory_mode_runs(mode):
    session = play(tool_level="V3", memory=mode)
    assert session.env.outcome == "success" and len(session.steps[-1]["prompt"]) == 2


def fake_reply(call=None, content=""):
    return {"content": content, "tool_call": call, "source": "native" if call else None,
            "tokens": {"prompt": 10, "completion": 2, "total": 12}, "latency_ms": 1}


def test_answer_without_tool_call_is_an_error(monkeypatch):
    monkeypatch.setattr(llm_client, "chat", lambda *a, **k: fake_reply(content="hello"))
    session = Session(demo_config(provider="lmstudio", model="m"))
    record = session.step()
    assert record["result"]["invalid"] and session.errors == 1 and session.tokens == 12


def test_model_failure_does_not_count_a_step(monkeypatch):
    def boom(*a, **k):
        raise llm_client.LLMError("down")
    monkeypatch.setattr(llm_client, "chat", boom)
    session = Session(demo_config(provider="lmstudio", model="m"))
    with pytest.raises(llm_client.LLMError):
        session.step()
    assert not session.steps and not session.done


def test_chat_against_an_openai_compatible_server(monkeypatch):
    """Native tool calls, JSON-in-text fallback and the reasoning_effort retry, over real HTTP."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen, mode = [], {"native": True}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200, {"data": [{"id": "text-embedding-x"}, {"id": "qwen/qwen3.5-2b"}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            if "reasoning_effort" in body and not mode["native"]:
                return self.reply(400, {"error": {"message": "unknown field reasoning_effort"}})
            message = {"role": "assistant", "content": '{"tool": "observe", "arguments": {}}'}
            if mode["native"]:
                message = {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "1", "type": "function",
                    "function": {"name": "move", "arguments": '{"direction": "right"}'}}]}
            self.reply(200, {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
                             "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                             "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("LMSTUDIO_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    try:
        info = llm_client.status("lmstudio")
        assert info["online"] and info["models"] == ["qwen/qwen3.5-2b"]
        tools = [{"name": "move", "description": "m", "parameters": {"type": "object", "properties": {}}},
                 {"name": "observe", "description": "o", "parameters": {"type": "object", "properties": {}}}]
        args = ("lmstudio", "qwen/qwen3.5-2b", [{"role": "user", "content": "go"}], tools, 0.2, 64)
        native = llm_client.chat(*args)
        assert native["tool_call"] == ("move", {"direction": "right"}) and native["source"] == "native"
        assert seen[0]["reasoning_effort"] == "none" and native["tokens"]["total"] == 8
        mode["native"] = False
        text = llm_client.chat(*args)
        assert text["tool_call"] == ("observe", {}) and text["source"] == "text"
        assert "reasoning_effort" not in seen[-1]
    finally:
        server.shutdown()


def test_offline_server_status(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9/v1")
    assert llm_client.status("ollama")["online"] is False
    with pytest.raises(llm_client.LLMError):
        llm_client.chat("ollama", "m", [{"role": "user", "content": "x"}], [], 0.2, 16)


def test_run_store_rejects_bad_ids_and_files(isolated_runs):
    with pytest.raises(ValueError):
        run_store.load("../app")
    with pytest.raises(ValueError):
        run_store.validate({"format": "other"})
    session = play(tool_level="V3")
    assert run_store.load(session.id)["score"] == session.score()
    (isolated_runs / "junk.json").write_text("[1, 2]")
    assert [r["id"] for r in run_store.list_runs()] == [session.id]
