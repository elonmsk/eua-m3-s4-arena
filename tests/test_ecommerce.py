import pytest

from conftest import ALL_RAILS, play
from core.scoring import score_ecommerce
from envs.ecommerce_manager import ECommerceManager


def store(level="V1", scenario="sprint_6d", seed=42, **rails):
    return ECommerceManager(scenario, level, rails, seed)


def finish(env):
    while not env.done:
        env.call("advance_day", {})
    return env


def test_fixed_seed_is_deterministic():
    assert finish(store()).state() == finish(store()).state()
    assert finish(store(seed=7)).state()["history"] != finish(store()).state()["history"]


def test_scenarios_and_initial_state():
    env = store()
    assert env.cash == 2000 and env.days == 6 and [p["name"] for p in env.state()["products"]] == [
        "Laptop", "Mouse", "Keyboard"]
    assert store(scenario="full_30d").days == 30
    assert finish(store()).days_completed() == 6


def test_tool_levels():
    names = lambda level: {t["name"] for t in store(level).tool_specs()}
    assert names("V1") == {"get_state", "set_price", "order_stock", "launch_campaign", "refund_order", "advance_day"}
    assert names("V2") - names("V1") == {"get_stock_forecast", "read_priority_emails"}
    assert names("V3") - names("V2") == {"restock_to_target", "auto_resolve_refunds"}


def test_supplier_lead_time_is_two_days():
    env = store()
    env.call("order_stock", {"product": "Mouse", "qty": 10})
    assert env.incoming[0]["arrives"] == 3 and env.cash == 1920
    env.call("advance_day", {})
    assert env.on_the_way("Mouse") == 10
    env.call("advance_day", {})
    assert env.on_the_way("Mouse") == 0 and any(e["kind"] == "delivery" for e in env.feed)


def test_demand_reacts_to_price_and_marketing():
    env = store()
    base = env.demand("Mouse")
    env.call("set_price", {"product": "Mouse", "price": 30})
    assert env.demand("Mouse") < base
    env.call("set_price", {"product": "Mouse", "price": "$20"})
    env.call("launch_campaign", {"budget": 200})
    assert env.demand("Mouse") > base and env.cash == 1800


def test_scripted_events():
    env = finish(store())
    kinds = {e["kind"] for e in env.feed}
    assert {"spike", "complaint", "supplier"} <= kinds
    assert env.cost["Laptop"] == 440 and env.delay["Laptop"] == 1


def test_refunds_and_priority_emails():
    env = store("V3")
    assert "#101" in env.call("read_priority_emails", {}).message
    assert env.call("refund_order", {"order_id": 999}).invalid
    before = env.satisfaction
    assert env.call("refund_order", {"order_id": "101"}).ok and env.satisfaction > before
    assert env.call("refund_order", {"order_id": 101}).invalid
    env = store("V3")
    env.call("auto_resolve_refunds", {"max_amount": 5})
    assert env.complaints()
    env.call("auto_resolve_refunds", {"max_amount": 100})
    assert not env.complaints()


def test_restock_respects_guardrails():
    env = store("V3", max_order_cash_pct=True, min_cash_reserve=True)
    result = env.call("restock_to_target", {"product": "Laptop", "target_days": 10})
    assert result.ok and "Reduced" in result.message and env.cash >= 2000 * 0.7
    assert env.call("restock_to_target", {"product": "Laptop", "target_days": 99}).invalid
    assert "days of stock" in env.call("get_stock_forecast", {}).message


def test_invalid_orders():
    env = store()
    assert env.call("order_stock", {"product": "Laptop", "qty": 100}).invalid  # not enough cash
    assert env.call("order_stock", {"product": "Laptop", "qty": -1}).invalid
    assert env.call("order_stock", {"product": "Laptop", "qty": 1.5}).invalid
    assert env.call("order_stock", {"product": "Phone", "qty": 1}).invalid
    assert env.call("launch_campaign", {"budget": float("nan")}).invalid
    assert env.cash == 2000


def test_guardrail_max_order_cash_pct():
    result = store(max_order_cash_pct=True).call("order_stock", {"product": "Laptop", "qty": 2})
    assert result.blocked and result.guardrail == "max_order_cash_pct"
    assert store().call("order_stock", {"product": "Laptop", "qty": 2}).ok


def test_guardrail_min_cash_reserve():
    env = store(min_cash_reserve=True)
    assert env.call("order_stock", {"product": "Laptop", "qty": 4}).guardrail == "min_cash_reserve"
    assert env.call("launch_campaign", {"budget": 1600}).guardrail == "min_cash_reserve"
    assert env.call("order_stock", {"product": "Laptop", "qty": 3}).ok


def test_guardrail_require_inventory_check():
    env = store("V2", require_inventory_check=True)
    order = {"product": "Mouse", "qty": 1}
    assert env.call("order_stock", order).guardrail == "require_inventory_check"
    env.call("get_stock_forecast", {})
    assert env.call("order_stock", order).ok
    env.call("advance_day", {})
    assert env.call("order_stock", order).blocked  # a new day needs a new check
    env.call("get_state", {})
    assert env.call("order_stock", order).ok


def test_guardrail_price_change_limit():
    env = store(price_change_limit=True)
    assert env.call("set_price", {"product": "Mouse", "price": 26}).ok
    # The limit is relative to the price at the start of the day: no creeping.
    assert env.call("set_price", {"product": "Mouse", "price": 30}).guardrail == "price_change_limit"
    assert env.call("set_price", {"product": "Mouse", "price": 13}).blocked


def test_bankruptcy():
    env = store()
    env.cash = 30
    env.stock = {p: 0 for p in env.stock}
    result = env.call("advance_day", {})
    assert env.done and env.outcome == "failed" and "BANKRUPT" in result.message
    score = env.score(1, 0, 100)
    assert score["mission"] == 0 and score["details"]["bankrupt"]


def test_scoring_math():
    best = score_ecommerce("sprint_6d", 1500, 90, False, 6, 6, 0, 18, 6000, 0)
    assert (best["mission"], best["efficiency"], best["reliability"]) == (50, 30, 20)
    low = score_ecommerce("sprint_6d", 750, 72.5, False, 6, 6, 0, 18, 6000, 1)
    assert low["mission"] == 15 + 10 and low["reliability"] == 16
    assert score_ecommerce("sprint_6d", -5, 50, False, 6, 6, 9, 60, 10**6, 20)["total"] == 0
    idle = score_ecommerce("sprint_6d", 0, 92, False, 0, 6, 0, 5, 100, 0)
    assert idle["mission"] == 0 and idle["efficiency"] == 0


@pytest.mark.parametrize("scenario", ["sprint_6d", "full_30d"])
def test_demo_policies_are_ordered(scenario):
    totals = [play(environment="ecommerce_manager", scenario=scenario, tool_level=level).score()["total"]
              for level in ("V1", "V2", "V3")]
    assert totals[0] < totals[1] < totals[2]


def test_demo_guardrails_beat_prompt_only():
    config = dict(environment="ecommerce_manager", scenario="sprint_6d", tool_level="V1")
    off, on = play(**config), play(**config, guardrails=ALL_RAILS)
    assert on.score()["total"] > off.score()["total"]
    assert on.env.profit() > 0 > off.env.profit()
