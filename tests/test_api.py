import json

import pytest
from fastapi.testclient import TestClient

import app as arena
from core import llm_client

client = TestClient(arena.app)


def start(**changes):
    body = {"environment": "warehouse_robot", "scenario": "easy", "tool_level": "V3", "provider": "demo",
            "team": "Team Alpha"}
    body.update(changes)
    response = client.post("/api/session/start", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def run_to_end(**changes):
    session = start(**changes)
    return client.post(f"/api/session/{session['session_id']}/run").json()


def test_pages_and_meta():
    assert "Agent Arena" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
    meta = client.get("/api/meta").json()
    assert {e["id"] for e in meta["environments"]} == {"warehouse_robot", "ecommerce_manager"}
    assert len(meta["memory_modes"]) == 4
    assert client.get("/api/llm/status?provider=demo").json()["online"]
    assert client.get("/api/llm/status?provider=nope").status_code == 422


def test_start_step_reset():
    session = start()
    sid = session["session_id"]
    stepped = client.post(f"/api/session/{sid}/step").json()
    assert stepped["step"]["n"] == 1 and stepped["totals"]["steps"] == 1
    assert set(stepped["step"]) >= {"prompt", "tool_call", "result", "tokens", "score_after"}
    reset = client.post(f"/api/session/{sid}/reset").json()
    assert reset["session_id"] != sid and reset["totals"]["steps"] == 0
    assert client.post(f"/api/session/{sid}/step").status_code == 404


@pytest.mark.parametrize("bad", [{"environment": "moon"}, {"scenario": "hard"}, {"tool_level": "V9"},
                                 {"provider": "cloud"}, {"memory": "x"}, {"temperature": 9}])
def test_start_rejects_bad_configuration(bad):
    body = dict({"provider": "demo"}, **bad)
    assert client.post("/api/session/start", json=body).status_code == 422


def test_step_after_the_end_changes_nothing():
    done = run_to_end()
    again = client.post(f"/api/session/{done['session_id']}/step").json()
    assert again["step"] is None and again["totals"]["steps"] == done["totals"]["steps"]


def test_model_error_is_reported(monkeypatch):
    def boom(*a, **k):
        raise llm_client.LLMError("Cannot reach LM Studio")
    monkeypatch.setattr(llm_client, "chat", boom)
    session = start(provider="lmstudio")
    response = client.post(f"/api/session/{session['session_id']}/step")
    assert response.status_code == 502 and "LM Studio" in response.json()["detail"]


def test_export_import_list_compare():
    a = run_to_end(tool_level="V1")
    b = run_to_end(tool_level="V3")
    exported = client.get(f"/api/session/{b['session_id']}/export").json()
    assert exported["format"] == "agent-arena-run/1" and exported["config"]["seed"] == 42
    assert exported["config"]["team"] == "Team Alpha" and exported["score"]["total"] > 80
    runs = client.get("/api/runs").json()
    assert {r["id"] for r in runs} == {a["session_id"], b["session_id"]}
    assert client.get(f"/api/runs/{b['session_id']}").json() == exported
    assert client.get("/api/runs/unknown").status_code == 404

    again = client.post("/api/runs/import", content=json.dumps(exported))
    assert again.status_code == 200 and again.json()["id"] == exported["id"]
    other = dict(exported, config=dict(exported["config"], team="Team Vector"))
    renamed = client.post("/api/runs/import", content=json.dumps(other)).json()
    assert renamed["id"] != exported["id"] and len(client.get("/api/runs").json()) == 3

    diff = client.get(f"/api/compare?a={a['session_id']}&b={b['session_id']}").json()
    assert diff["same_world"] and diff["delta"]["total"] > 40
    assert diff["delta"]["total"] == round(diff["b"]["score"]["total"] - diff["a"]["score"]["total"], 1)


@pytest.mark.parametrize("payload", ["not json", "[1]", '{"format": "agent-arena-run/1", "id": "../x"}',
                                     '{"format": "agent-arena-run/1", "id": "ok", "score": 1}'])
def test_import_rejects_bad_files(payload):
    assert client.post("/api/runs/import", content=payload).status_code == 422


def test_import_rejects_tampered_steps():
    run = run_to_end()
    exported = client.get(f"/api/session/{run['session_id']}/export").json()
    exported["steps"][0]["n"] = "<img src=x>"
    assert client.post("/api/runs/import", content=json.dumps(exported)).status_code == 422


def test_interface_forbids_inline_scripts():
    assert "script-src 'self'" in client.get("/").headers["content-security-policy"]


def test_only_local_hosts_are_served():
    assert client.get("/api/runs", headers={"host": "evil.example"}).status_code == 400
