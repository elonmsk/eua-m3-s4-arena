"""Shared helpers of the test suite."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import run_store  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_runs(tmp_path, monkeypatch):
    """Tests never write into the real runs/ folder."""
    monkeypatch.setattr(run_store, "RUNS_DIR", tmp_path / "runs")
    return tmp_path / "runs"


ALL_RAILS = {name: True for name in (
    "anti_loop", "battery_guard", "max_steps", "max_order_cash_pct", "min_cash_reserve",
    "require_inventory_check", "price_change_limit")}


def demo_config(**changes):
    config = {"environment": "warehouse_robot", "scenario": "easy", "tool_level": "V1", "provider": "demo",
              "guardrails": {}, "memory": "sliding_window"}
    config.update(changes)
    return config


def play(**changes):
    from core.agent_loop import Session
    session = Session(demo_config(**changes))
    while not session.done:
        session.step()
    return session
