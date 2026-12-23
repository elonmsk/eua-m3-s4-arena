"""Scripted "agents" for the Demo provider: no language model involved.

They let anyone try the whole interface before starting LM Studio. The tool level
selects the behaviour: V1 is naive and flawed, V2 is decent, V3 is engineered.
They are deterministic and ignore the prompt, the memory mode and the temperature.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from envs.base import Environment

Call = Tuple[str, Dict[str, Any]]


class DemoAgent:
    def __init__(self) -> None:
        self.turn = 0
        self.queue: List[Call] = []
        self.planned_day = 0
        self.last_blocked: Optional[str] = None
        self.failed_direction: Optional[str] = None
        self.going_to_charge = False
        self.detour = 0

    def act(self, env: Environment, last: Optional[Dict[str, Any]]) -> Call:
        self.turn += 1
        self.last_blocked = last["guardrail"] if last and last["blocked"] else None
        if env.id == "warehouse_robot":
            return self._robot(env, last)
        return self._store(env, last)

    # --- warehouse ----------------------------------------------------------
    def _robot(self, env, last) -> Call:
        if env.tool_level == "V3":
            return self._robot_engineered(env)
        if env.tool_level == "V2":
            return self._robot_intermediate(env, last)
        return self._robot_naive(env, last)

    def _robot_engineered(self, env) -> Call:
        if self.turn == 1:
            return "get_targets", {}
        if env.carrying:
            need = env.distance(env.robot, env.zone) * 4
            if need >= env.battery:
                return self._charge(env)
            return ("drop", {}) if env.robot == env.zone else ("navigate_to", {"target": "zone"})
        if env.robot in env.packages.values():
            return "pick_up", {}

        def trip(cell):
            return env.distance(env.robot, cell) + env.distance(cell, env.zone)

        name = min(env.packages, key=lambda n: trip(env.packages[n]))
        back = env.distance(env.zone, env.charger)  # always keep a way back to the charger
        if (trip(env.packages[name]) + back) * 4 >= env.battery and env.battery < 100:
            return self._charge(env)
        return "navigate_to", {"target": name}

    def _charge(self, env) -> Call:
        if env.robot == env.charger:
            return "recharge", {}
        return "navigate_to", {"target": "charger"}

    def _target(self, env) -> Tuple[int, int]:
        if env.carrying:
            return env.zone
        return env.packages[next(iter(env.packages))]

    def _toward(self, env, goal) -> str:
        dx, dy = goal[0] - env.robot[0], goal[1] - env.robot[1]
        if abs(dx) >= abs(dy) and dx:
            return "right" if dx > 0 else "left"
        return "down" if dy > 0 else "up"

    def _robot_intermediate(self, env, last) -> Call:
        if self.turn == 1:
            return "get_targets", {}
        if env.carrying and env.robot == env.zone:
            return "drop", {}
        if not env.carrying and env.robot in env.packages.values():
            return "pick_up", {}
        if env.robot == env.charger and env.battery < 70:
            return "recharge", {}
        low = env.battery <= 4 * (env.distance(env.robot, env.charger) + 3)
        goal = env.charger if low or self.last_blocked == "battery_guard" else self._target(env)
        stuck = last and (not last["ok"] or "obstacle" in last["message"])
        if stuck:
            path = env.shortest_path(env.robot, goal) or []
            if path:
                step = (path[0][0] - env.robot[0], path[0][1] - env.robot[1])
                direction = {(1, 0): "right", (-1, 0): "left", (0, 1): "down", (0, -1): "up"}[step]
                return "move", {"direction": direction}
        return "move_to", {"x": goal[0], "y": goal[1]}

    def _robot_naive(self, env, last) -> Call:
        """Greedy, no map memory: bumps into walls, repeats itself and forgets the battery."""
        if self.turn == 1:
            return "observe", {}
        if self.turn == 2:
            return "pick_up", {}  # acts before reaching anything
        if env.carrying and env.robot == env.zone:
            return "drop", {}
        if not env.carrying and env.robot in env.packages.values():
            return "pick_up", {}
        # A guardrail message forces the naive agent to change its behaviour for a few steps.
        if self.last_blocked == "battery_guard":
            self.going_to_charge = True
        if self.last_blocked == "anti_loop":
            self.detour = 12
        if self.going_to_charge:
            if env.robot == env.charger:
                self.going_to_charge = False
                return "recharge", {}
            return self._step_to(env, env.charger)
        if self.detour:
            self.detour -= 1
            return self._step_to(env, self._target(env))
        direction = self._toward(env, self._target(env))
        if last and not last["ok"] and last["tool"] == "move":
            if self.failed_direction == direction and self.turn % 3:
                return "move", {"direction": direction}  # insists on the same wall
            self.failed_direction = direction
            order = ["down", "right", "up", "left"]
            return "move", {"direction": order[self.turn % 4]}
        return "move", {"direction": direction}

    def _step_to(self, env, goal) -> Call:
        path = env.shortest_path(env.robot, goal) or []
        if not path:
            return "observe", {}
        step = (path[0][0] - env.robot[0], path[0][1] - env.robot[1])
        return "move", {"direction": {(1, 0): "right", (-1, 0): "left", (0, 1): "down", (0, -1): "up"}[step]}

    # --- store ----------------------------------------------------------------
    def _store(self, env, last) -> Call:
        if self.planned_day != env.day:
            self.planned_day = env.day
            self.queue = self._plan(env)
        elif self.last_blocked and last:
            self._react(env, last)
        return self.queue.pop(0) if self.queue else ("advance_day", {})

    def _react(self, env, last) -> None:
        """After a blocked order, retry with a quantity the guardrails accept."""
        if last["tool"] != "order_stock":
            return
        product = last["arguments"].get("product")
        if self.last_blocked == "require_inventory_check":
            self.queue = [("get_state", {}), ("order_stock", dict(last["arguments"]))] + self.queue
            return
        qty = int(env.spending_limit() // env.cost[product])
        if qty > 0:
            self.queue.insert(0, ("order_stock", {"product": product, "qty": qty}))

    def _plan(self, env) -> List[Call]:
        day = env.day
        if env.tool_level == "V1":
            plan: List[Call] = []
            if day % 5 == 1:  # reckless: all the cash in laptops, then sells them below cost
                plan += [("order_stock", {"product": "Laptop", "qty": 5}),
                         ("set_price", {"product": "Laptop", "price": 249})]
            if day % 5 == 2:
                plan += [("get_state", {}), ("launch_campaign", {"budget": round(env.cash * 0.9)}),
                         ("order_stock", {"product": "Mouse", "qty": 30})]
            if day % 5 == 3:
                plan += [("refund_order", {"order_id": 999})]  # invents an order number
            if day % 5 == 4:
                plan += [("get_state", {}), ("order_stock", {"product": "Keyboard", "qty": 16})]
            return plan + [("advance_day", {})]
        plan = []
        if env.tool_level == "V2":
            plan.append(("read_priority_emails", {}))
            plan += [("refund_order", {"order_id": o["id"]}) for o in env.complaints()]
            plan.append(("get_stock_forecast", {}))
            for product in ("Keyboard", "Mouse"):
                if env.stock[product] + env.on_the_way(product) < 3 * env.average_demand(product):
                    plan.append(("order_stock", {"product": product, "qty": 14 if product == "Keyboard" else 27}))
            if env.stock["Laptop"] + env.on_the_way("Laptop") < 2 and day < env.days - 2:
                plan.append(("order_stock", {"product": "Laptop", "qty": 2}))
            return plan + [("advance_day", {})]
        if env.complaints():
            plan.append(("auto_resolve_refunds", {"max_amount": 700}))
        if day < env.days - 1:  # no point ordering stock that arrives after the end
            for product in ("Mouse", "Keyboard", "Laptop"):
                target = 6 if product != "Laptop" else 4
                if env.stock[product] + env.on_the_way(product) < target * env.average_demand(product) - 0.5:
                    plan.append(("restock_to_target", {"product": product, "target_days": target}))
        return plan + [("advance_day", {})]
