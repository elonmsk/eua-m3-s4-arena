import pytest

from conftest import ALL_RAILS, play
from core.scoring import score_warehouse
from envs.warehouse_robot import MOVE_COST, WarehouseRobot


def robot(scenario="easy", level="V1", **rails):
    return WarehouseRobot(scenario, level, rails)


@pytest.mark.parametrize("scenario,packages", [("easy", 2), ("challenge", 3)])
def test_scenarios_are_deterministic_and_solvable(scenario, packages):
    a, b = robot(scenario), robot(scenario)
    assert a.state() == b.state()
    assert a.total == packages and 0 < a.optimal_steps < 80
    for cell in list(a.packages.values()) + [a.zone, a.charger]:
        assert a.shortest_path(a.robot, cell) is not None


def test_challenge_cannot_be_done_without_recharging():
    env = robot("challenge")
    moves_without_charger = env.optimal_steps - 2 * env.total
    assert moves_without_charger * MOVE_COST > env.battery


def test_tool_levels():
    names = lambda level: {t["name"] for t in robot(level=level).tool_specs()}
    assert names("V1") == {"observe", "move", "pick_up", "drop", "recharge"}
    assert names("V2") - names("V1") == {"move_to", "get_targets"}
    assert names("V3") - names("V2") == {"find_shortest_path", "navigate_to", "check_battery_margin"}
    result = robot(level="V1").call("navigate_to", {"target": "zone"})
    assert result.invalid and "Unknown tool" in result.message


def test_move_costs_battery_and_walls_are_invalid():
    env = robot()
    assert env.call("move", {"direction": "right"}).ok
    assert env.robot == (1, 0) and env.battery == 96
    wall = env.call("move", {"direction": "up"})
    assert wall.invalid and env.battery == 96
    assert env.call("move", {"direction": "diagonal"}).invalid
    assert env.call("move", {}).invalid


def test_move_to_stops_before_obstacle():
    env = robot(level="V2")
    env.robot = (0, 1)
    result = env.call("move_to", {"x": "6", "y": 1})  # numbers sent as strings are accepted
    assert env.robot == (1, 1) and "obstacle" in result.message


def test_v3_pathfinding_delivers_everything():
    env = robot(level="V3")
    assert "moves" in env.call("find_shortest_path", {"target": "package_1"}).message
    assert env.call("find_shortest_path", {"target": "nowhere"}).invalid
    for name in ("package_1", "package_2"):
        assert env.call("navigate_to", {"target": name}).ok
        assert env.call("pick_up", {}).ok
        assert env.call("navigate_to", {"target": "zone"}).ok
        assert env.call("drop", {}).ok
    assert env.done and env.outcome == "success"
    assert "SAFE" in robot(level="V3").call("check_battery_margin", {}).message
    assert env.call("observe", {}).invalid  # nothing happens after the end


def test_pick_drop_recharge_rules():
    env = robot()
    assert env.call("pick_up", {}).invalid
    assert env.call("drop", {}).invalid
    assert env.call("recharge", {}).invalid
    env.robot, env.battery = env.charger, 20
    assert env.call("recharge", {}).ok and env.battery == 100


def test_empty_battery_fails_the_mission():
    env = robot()
    env.battery = MOVE_COST
    env.call("move", {"direction": "right"})
    assert env.battery == 0 and env.done and env.outcome == "failed"


def test_anti_loop_blocks_third_identical_action():
    env = robot(anti_loop=True)
    assert env.call("observe", {}).ok and env.call("observe", {}).ok
    blocked = env.call("observe", {})
    assert blocked.blocked and blocked.guardrail == "anti_loop"


def test_anti_loop_blocks_oscillation_but_not_a_straight_walk():
    env = robot(anti_loop=True)
    for _ in range(5):
        assert env.call("move", {"direction": "right"}).ok
    env = robot(anti_loop=True)
    assert env.call("move", {"direction": "right"}).ok
    assert env.call("move", {"direction": "left"}).ok
    assert env.call("move", {"direction": "right"}).blocked


def test_battery_guard():
    env = robot(battery_guard=True)
    env.battery = 16
    result = env.call("move", {"direction": "right"})  # towards a package, too far to come back
    assert result.blocked and result.guardrail == "battery_guard"
    assert env.call("move", {"direction": "down"}).ok  # towards the charger
    unguarded = robot()
    unguarded.battery = 16
    assert unguarded.call("move", {"direction": "right"}).ok


def test_battery_guard_checks_long_trips_that_pass_closer_to_the_charger():
    env = robot("challenge", "V3", battery_guard=True)
    env.robot, env.battery = env.zone, 52
    del env.packages["package_1"]
    assert env.call("navigate_to", {"target": "package_2"}).guardrail == "battery_guard"
    assert env.call("navigate_to", {"target": "charger"}).ok


def test_battery_guard_refuses_a_delivery_that_cannot_be_completed():
    env = robot(level="V3", battery_guard=True)
    env.call("navigate_to", {"target": "package_1"})
    env.call("pick_up", {})
    env.battery = 8
    assert env.call("navigate_to", {"target": "zone"}).guardrail == "battery_guard"


def test_max_steps_guardrail():
    session = play(scenario="challenge", guardrails={"max_steps": True}, max_steps=5)
    assert len(session.steps) == 5 and session.status() == "stopped_at_step_limit"
    off = play(scenario="challenge", guardrails={"max_steps": False}, max_steps=5)
    assert len(off.steps) > 5


def test_scoring_math():
    best = score_warehouse(2, 2, 20, 20, 100, 0)
    assert (best["mission"], best["efficiency"], best["reliability"], best["total"]) == (50, 30, 20, 100)
    half = score_warehouse(1, 2, 20, 40, 50, 2)
    assert half["mission"] == 25 and half["reliability"] == 12
    assert half["efficiency"] == pytest.approx(25 * 0.5 * 0.5 + 5 * 0.5 * 0.5, abs=0.1)
    nothing = score_warehouse(0, 2, 20, 2, 100, 9)
    assert nothing["total"] == 0


@pytest.mark.parametrize("scenario", ["easy", "challenge"])
def test_demo_v3_beats_v1(scenario):
    v1, v3 = play(scenario=scenario, tool_level="V1"), play(scenario=scenario, tool_level="V3")
    assert v3.env.outcome == "success" and v1.env.outcome != "success"
    assert v3.score()["total"] > v1.score()["total"] + 40
    again = play(scenario=scenario, tool_level="V1")
    assert [s["tool_call"] for s in again.steps] == [s["tool_call"] for s in v1.steps]


def test_demo_guardrail_helps():
    off = play(scenario="challenge", tool_level="V2")
    on = play(scenario="challenge", tool_level="V2", guardrails=ALL_RAILS)
    assert on.score()["total"] > off.score()["total"]
