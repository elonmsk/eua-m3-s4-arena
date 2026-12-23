"""Environment 01: a warehouse robot on a deterministic 8x6 grid.

Coordinates are (x, y): x goes from 0 (left) to 7 (right), y from 0 (top) to 5 (bottom).
Each move costs 4% of battery. An empty battery away from the charger ends the mission.
"""
from __future__ import annotations

from collections import deque
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from core.scoring import score_warehouse

from .base import Environment, ToolResult, tool

WIDTH, HEIGHT = 8, 6
MOVE_COST = 4
DIRECTIONS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
Cell = Tuple[int, int]

# Fixed, hand-designed maps: every run of a scenario starts from the same world.
# R = robot, C = charger, G = green delivery zone, # = wall, 1-3 = packages
MAPS = {
    "easy": {
        "battery": 100,
        "grid": [
            "R.......",
            "..#...1.",
            "..#.#...",
            "..#.#...",
            ".2..#.G.",
            "C.......",
        ],
    },
    "challenge": {
        "battery": 60,
        "grid": [
            "R..#...1",
            ".#.#.#..",
            ".#...#..",
            ".####...",
            "...C..#G",
            "2.#...3.",
        ],
    },
}


class WarehouseRobot(Environment):
    id = "warehouse_robot"
    title = "Warehouse Robot"
    scenarios = {"easy": "Easy: 2 packages, full battery", "challenge": "Challenge: 3 packages, tight battery"}
    guardrail_specs = {
        "anti_loop": "Block repeated actions and back-and-forth moves",
        "battery_guard": "Block trips to a package when the charger would be out of reach",
        "max_steps": "Stop the run after the step limit",
    }
    default_max_steps = {"easy": 40, "challenge": 40}
    hard_step_cap = 120
    goal = "Deliver every package to the green zone without running out of battery."
    default_prompt = (
        "You are the controller of a warehouse robot on an 8x6 grid. x goes right (0-7), y goes down (0-5).\n"
        "Mission: deliver every package to the green zone. You carry one package at a time.\n\n"
        "Rules:\n"
        "- Go to a package, call pick_up, go to the green zone, call drop.\n"
        "- Every move costs 4% battery. Recharge on the charger before the battery runs out.\n"
        "- Never walk into walls and never repeat an action that failed."
    )

    level_hints = {
        "V1": "You only have low-level actions: use observe to see the map, then move one cell at a time.",
        "V2": "get_targets gives exact coordinates. move_to moves in straight lines and stops at walls.",
        "V3": "To travel, always use navigate_to with a target name (package_1, zone, charger): "
              "Python finds the way around the walls for you.",
    }

    def __init__(self, scenario: str, tool_level: str = "V1", guardrails=None, seed: int = 42):
        super().__init__(scenario, tool_level, guardrails, seed)
        layout = MAPS[scenario]
        self.walls = set()
        self.zone: Cell = (0, 0)
        self.charger: Cell = (0, 0)
        self.robot: Cell = (0, 0)
        packages: Dict[str, Cell] = {}
        for y, row in enumerate(layout["grid"]):
            for x, char in enumerate(row):
                if char == "#":
                    self.walls.add((x, y))
                elif char == "R":
                    self.robot = (x, y)
                elif char == "C":
                    self.charger = (x, y)
                elif char == "G":
                    self.zone = (x, y)
                elif char.isdigit():
                    packages["package_" + char] = (x, y)
        self.packages = dict(sorted(packages.items()))  # still on the floor
        self.total = len(packages)
        self.carrying: Optional[str] = None
        self.delivered: List[str] = []
        self.battery = layout["battery"]
        self.moves = 0
        self.history: List[Tuple[Any, ...]] = []  # (state signature, action) for loop detection
        self.positions: List[Cell] = [self.robot]
        self.last_path: List[Cell] = [self.robot]
        self.optimal_steps = self._optimal_steps()

    # --- geometry ---------------------------------------------------------
    def free(self, cell: Cell) -> bool:
        x, y = cell
        return 0 <= x < WIDTH and 0 <= y < HEIGHT and cell not in self.walls

    def shortest_path(self, start: Cell, goal: Cell) -> Optional[List[Cell]]:
        """Breadth-first search. Returns the cells after `start`, or None if unreachable."""
        queue = deque([start])
        parents: Dict[Cell, Optional[Cell]] = {start: None}
        while queue:
            current = queue.popleft()
            if current == goal:
                path = []
                while parents[current] is not None:
                    path.append(current)
                    current = parents[current]
                return path[::-1]
            for dx, dy in DIRECTIONS.values():
                nxt = (current[0] + dx, current[1] + dy)
                if self.free(nxt) and nxt not in parents:
                    parents[nxt] = current
                    queue.append(nxt)
        return None

    def distance(self, a: Cell, b: Cell) -> int:
        path = self.shortest_path(a, b)
        return 10**6 if path is None else len(path)

    def _optimal_steps(self) -> int:
        """Exact minimum number of low-level actions (moves, pick_up, drop, recharge)."""
        names = list(self.packages)
        cells = [self.packages[n] for n in names]
        full = (1 << len(names)) - 1
        start = (self.robot, -1, 0, self.battery)
        queue = deque([(start, 0)])
        seen = {start}
        while queue:
            (pos, carried, done, battery), depth = queue.popleft()
            if done == full:
                return depth
            nexts = []
            if battery > 0:
                for dx, dy in DIRECTIONS.values():
                    cell = (pos[0] + dx, pos[1] + dy)
                    if self.free(cell):
                        nexts.append((cell, carried, done, battery - MOVE_COST))
            if carried < 0:
                for i, cell in enumerate(cells):
                    if cell == pos and not done & (1 << i):
                        nexts.append((pos, i, done, battery))
            elif pos == self.zone:
                nexts.append((pos, -1, done | (1 << carried), battery))
            if pos == self.charger and battery < 100:
                nexts.append((pos, carried, done, 100))
            for state in nexts:
                if state not in seen:
                    seen.add(state)
                    queue.append((state, depth + 1))
        raise ValueError("This map cannot be solved")

    # --- tools --------------------------------------------------------------
    def tool_specs(self) -> List[Dict[str, Any]]:
        specs = [
            tool("observe", "Look at the whole warehouse map."),
            tool("move", "Move the robot by one cell.", direction=["up", "down", "left", "right"]),
            tool("pick_up", "Pick up the package on the robot's cell."),
            tool("drop", "Deliver the carried package (only on the green zone)."),
            tool("recharge", "Recharge the battery to 100% (only on the charger)."),
        ]
        if self.tool_level in ("V2", "V3"):
            specs += [
                tool("move_to", "Move in a straight line towards (x, y): first along x, then along y. "
                                "Stops before any obstacle.", x="int", y="int"),
                tool("get_targets", "Exact coordinates of the packages, green zone and charger."),
            ]
        if self.tool_level == "V3":
            specs += [
                tool("find_shortest_path", "Shortest path to a target: package_1, package_2, package_3, "
                                           "zone, charger or 'x,y'.", target="str"),
                tool("navigate_to", "Drive to a target along the shortest path: package_1, package_2, "
                                    "package_3, zone, charger or 'x,y'.", target="str"),
                tool("check_battery_margin", "Check which trips are safe with the current battery."),
            ]
        return specs

    def resolve(self, target: str) -> Optional[Cell]:
        key = target.strip().lower().replace(" ", "_")
        if key in ("zone", "green_zone", "delivery_zone", "g"):
            return self.zone
        if key in ("charger", "recharge_station", "charging_station", "c"):
            return self.charger
        if key in self.packages:
            return self.packages[key]
        parts = key.strip("()[]").replace("_", "").split(",")
        if len(parts) == 2 and all(p.lstrip("-").isdigit() for p in parts):
            return (int(parts[0]), int(parts[1]))
        return None

    def _planned_route(self, name: str, args: Dict[str, Any]) -> List[Cell]:
        """Cells the robot would cross if this movement tool ran now."""
        x, y = self.robot
        if name == "move":
            dx, dy = DIRECTIONS[args["direction"]]
            return [(x + dx, y + dy)] if self.free((x + dx, y + dy)) else []
        if name == "move_to":
            route = []
            tx, ty = args["x"], args["y"]
            for axis, goal in ((0, tx), (1, ty)):
                while (x, y)[axis] != goal:
                    step = 1 if goal > (x, y)[axis] else -1
                    nxt = (x + step, y) if axis == 0 else (x, y + step)
                    if not self.free(nxt):
                        break
                    x, y = nxt
                    route.append(nxt)
            return route
        if name == "navigate_to":
            cell = self.resolve(args["target"])
            return (self.shortest_path(self.robot, cell) or []) if cell and self.free(cell) else []
        return []

    # --- guardrails ---------------------------------------------------------
    def _signature(self, name: str, args: Dict[str, Any]) -> Tuple[Any, ...]:
        return (self.robot, self.battery, self.carrying, len(self.delivered), name, tuple(sorted(args.items())))

    def guard(self, name: str, args: Dict[str, Any]) -> Optional[ToolResult]:
        route = self._planned_route(name, args)
        if self.guardrails["anti_loop"]:
            # "Identical" means same action from the same situation: walking 3 cells right is not a loop.
            same = self._signature(name, args)
            if len(self.history) >= 2 and self.history[-2:] == [same, same]:
                return self._block("anti_loop", f"{name} was tried 3 times in the same situation. Do something else.")
            if route and len(self.positions) >= 3:
                a, b, c = self.positions[-3:]
                if a == c and a != b and route[-1] == b:
                    return self._block("anti_loop", "You are going back and forth between two cells. "
                                                    "Pick another direction.")
        if self.guardrails["battery_guard"] and route and self.carrying is None:
            end = route[-1]
            approached = []
            if end in self.packages.values():  # a trip that ends on a package
                approached = [end]
            elif self.distance(end, self.charger) >= self.distance(self.robot, self.charger):
                approached = [c for c in self.packages.values()
                              if self.distance(end, c) < self.distance(self.robot, c)]
            if approached:
                if all(
                    MOVE_COST * (self.distance(self.robot, c) + self.distance(c, self.charger)) > self.battery
                    for c in approached
                ):
                    return self._block("battery_guard", f"Battery {self.battery}% is too low to reach a package and "
                                                        "then the charger. Go to the charger and recharge.")
        if self.guardrails["battery_guard"] and route and self.carrying is not None:
            end = route[-1]
            if (self.distance(end, self.zone) < self.distance(self.robot, self.zone)
                    and (end == self.zone or self.distance(end, self.charger) >= self.distance(self.robot, self.charger))
                    and MOVE_COST * self.distance(self.robot, self.zone) > self.battery):
                return self._block("battery_guard", f"Battery {self.battery}% cannot reach the green zone. "
                                                    "Go to the charger and recharge.")
        return None

    def _block(self, rule: str, message: str) -> ToolResult:
        return ToolResult(False, f"BLOCKED by {rule}: {message}", blocked=True, guardrail=rule)

    def after_call(self, name, args, result):
        self.history.append(self._before + (name, tuple(sorted(args.items()))))
        if result.ok and self.positions[-1] != self.robot:
            self.positions.append(self.robot)

    def call(self, name, args=None):
        self._before = (self.robot, self.battery, self.carrying, len(self.delivered))
        self.last_path = [self.robot]
        return super().call(name, args)

    # --- execution ----------------------------------------------------------
    def execute(self, name: str, args: Dict[str, Any]) -> ToolResult:
        if name == "observe":
            return ToolResult(True, self.ascii_map())
        if name == "get_targets":
            return ToolResult(True, self.targets_text())
        if name == "check_battery_margin":
            return ToolResult(True, self.battery_report())
        if name == "find_shortest_path":
            cell = self.resolve(args["target"])
            path = self.shortest_path(self.robot, cell) if cell and self.free(cell) else None
            if path is None:
                return ToolResult(False, f"No path: unknown or unreachable target '{args['target']}'.", invalid=True)
            return ToolResult(True, f"Shortest path to {args['target']} {cell}: {len(path)} moves "
                                    f"({len(path) * MOVE_COST}% battery): {path}")
        if name in ("move", "move_to", "navigate_to"):
            return self._drive(name, args)
        if name == "pick_up":
            if self.carrying:
                return ToolResult(False, f"Already carrying {self.carrying}.", invalid=True)
            here = [n for n, c in self.packages.items() if c == self.robot]
            if not here:
                return ToolResult(False, f"No package at {self.robot}.", invalid=True)
            self.carrying = here[0]
            del self.packages[here[0]]
            return ToolResult(True, f"Picked up {self.carrying}. Take it to the green zone {self.zone}.")
        if name == "drop":
            if not self.carrying:
                return ToolResult(False, "You are not carrying a package.", invalid=True)
            if self.robot != self.zone:
                return ToolResult(False, f"You can only drop on the green zone {self.zone}, you are at "
                                         f"{self.robot}.", invalid=True)
            self.delivered.append(self.carrying)
            message = f"Delivered {self.carrying} ({len(self.delivered)}/{self.total})."
            self.carrying = None
            if len(self.delivered) == self.total:
                self.done, self.outcome = True, "success"
                message += " Mission complete!"
            return ToolResult(True, message)
        if name == "recharge":
            if self.robot != self.charger:
                return ToolResult(False, f"No charger at {self.robot}. The charger is elsewhere.", invalid=True)
            if self.battery >= 100:
                return ToolResult(False, "Battery is already full.", invalid=True)
            self.battery = 100
            return ToolResult(True, "Battery recharged to 100%.")
        raise AssertionError(name)

    def _drive(self, name: str, args: Dict[str, Any]) -> ToolResult:
        if name == "navigate_to":
            key = args["target"].strip().lower().replace(" ", "_")
            if key == self.carrying:
                return ToolResult(False, f"{key} is already on board: navigate_to zone, then drop.", invalid=True)
            if key in self.delivered:
                left = ", ".join(self.packages) or "none"
                return ToolResult(False, f"{key} is already delivered. Packages left: {left}.", invalid=True)
            cell = self.resolve(args["target"])
            if cell is None or not self.free(cell):
                return ToolResult(False, f"Unknown or unreachable target '{args['target']}'.", invalid=True)
            if cell == self.robot:
                return ToolResult(False, f"You are already there. {self.here_text()}".strip(), invalid=True)
        route = self._planned_route(name, args)
        if not route:
            if name == "move_to" and (args["x"], args["y"]) == self.robot:
                return ToolResult(False, f"You are already at {self.robot}. {self.here_text()}".strip(), invalid=True)
            if name == "move":
                return ToolResult(False, f"Cannot move {args['direction']} from {self.robot}: wall or edge of "
                                         "the warehouse.", invalid=True)
            return ToolResult(False, f"Cannot move from {self.robot}: already there or blocked.", invalid=True)
        for cell in route:
            self.robot = cell
            self.battery = max(0, self.battery - MOVE_COST)
            self.moves += 1
            self.last_path.append(cell)
            if self.battery == 0:
                break
        if self.battery == 0 and self.robot != self.charger:
            self.done, self.outcome = True, "failed"
            return ToolResult(True, f"Moved to {self.robot}. BATTERY EMPTY: mission failed.")
        message = f"Moved to {self.robot}. Battery {self.battery}%."
        if name == "move_to" and self.robot != (args["x"], args["y"]):
            message += f" Stopped before an obstacle, ({args['x']}, {args['y']}) not reached."
        return ToolResult(True, message)

    # --- text given to the model ---------------------------------------------
    def ascii_map(self) -> str:
        rows = []
        for y in range(HEIGHT):
            row = []
            for x in range(WIDTH):
                cell = (x, y)
                char = "."
                if cell in self.walls:
                    char = "#"
                if cell == self.zone:
                    char = "G"
                if cell == self.charger:
                    char = "C"
                for name, pos in self.packages.items():
                    if pos == cell:
                        char = name[-1]
                if cell == self.robot:
                    char = "R"
                row.append(char)
            rows.append(f"y={y} " + " ".join(row))
        return ("Map (R robot, # wall, G green zone, C charger, 1-3 packages)\n"
                "    " + " ".join(str(x) for x in range(WIDTH)) + "  <- x\n" + "\n".join(rows))

    def targets_text(self) -> str:
        packages = ", ".join(f"{n} at {c}" for n, c in self.packages.items()) or "none left on the floor"
        return f"Packages: {packages}. Green zone: {self.zone}. Charger: {self.charger}."

    def battery_report(self) -> str:
        lines = [f"Battery {self.battery}% = {self.battery // MOVE_COST} moves."]
        to_charger = self.distance(self.robot, self.charger)
        lines.append(f"Charger: {to_charger} moves ({'reachable' if to_charger * MOVE_COST <= self.battery else 'OUT OF REACH'}).")
        if self.carrying:
            need = self.distance(self.robot, self.zone)
            lines.append(f"Deliver {self.carrying}: {need} moves ({'SAFE' if need * MOVE_COST < self.battery else 'RECHARGE FIRST'}).")
        else:
            for name, cell in self.packages.items():
                # Full trip: fetch, deliver, and still be able to come back to the charger.
                need = (self.distance(self.robot, cell) + self.distance(cell, self.zone)
                        + self.distance(self.zone, self.charger))
                lines.append(f"{name} round trip: {need} moves ({'SAFE' if need * MOVE_COST <= self.battery else 'RECHARGE FIRST'}).")
        return " ".join(lines)

    def here_text(self) -> str:
        """What the robot's sensors see on its own cell, with the action it allows."""
        here = [n for n, c in self.packages.items() if c == self.robot]
        if self.carrying and self.robot != self.zone:
            return f"Your task now: take {self.carrying} to the green zone at {self.zone}."
        if here and not self.carrying:
            return f"{here[0]} is on your cell: you can call pick_up."
        if self.robot == self.zone:
            return "You are on the green zone" + (": you can call drop." if self.carrying else ".")
        if self.robot == self.charger:
            return "You are on the charger" + (": you can call recharge." if self.battery < 100 else ".")
        return ""

    def observation(self) -> str:
        return (f"Robot at {self.robot}. Battery {self.battery}%. Carrying: {self.carrying or 'nothing'}. "
                f"Delivered {len(self.delivered)}/{self.total}. {self.here_text()} {self.alerts()}").strip()

    def alerts(self) -> str:
        """V3 only: facts computed by Python so that the model does not have to."""
        if self.tool_level != "V3" or self.done:
            return ""
        notes = []
        if self.packages and not self.carrying:
            notes.append("Packages still on the floor: " + ", ".join(self.packages) + ".")
        goals = [self.zone] if self.carrying else list(self.packages.values())
        if goals and self.battery < 100:
            # Cheapest useful trip that still ends at a charger or at the last delivery.
            need = min(self.distance(self.robot, g) + (self.distance(g, self.charger) if self.carrying else
                       self.distance(g, self.zone) + self.distance(self.zone, self.charger)) for g in goals)
            if need * MOVE_COST > self.battery and self.robot != self.charger:
                notes.append("LOW BATTERY: your next step is navigate_to charger, then recharge.")
                return " ".join(notes)
        if self.carrying and self.robot != self.zone:
            notes.append('NEXT: navigate_to(target="zone").')
        return " ".join(notes)

    def facts(self, name: str, result: ToolResult) -> Dict[str, str]:
        facts = {"position": str(self.robot), "battery": f"{self.battery}%",
                 "delivered": f"{len(self.delivered)}/{self.total}", "carrying": self.carrying or "nothing"}
        if result.ok and name in ("observe", "get_targets"):
            facts["targets"] = self.targets_text()
        if result.ok and name == "observe":
            facts["walls"] = str(sorted(self.walls))
        if result.ok and name == "find_shortest_path":
            facts["last_path"] = result.message
        return facts

    def state(self) -> Dict[str, Any]:
        return {
            "width": WIDTH, "height": HEIGHT,
            "walls": sorted(self.walls), "zone": self.zone, "charger": self.charger,
            "robot": self.robot, "path": self.last_path, "battery": self.battery,
            "packages": {n: c for n, c in self.packages.items()},
            "carrying": self.carrying, "delivered": len(self.delivered), "total": self.total,
            "moves": self.moves, "optimal_steps": self.optimal_steps,
            "done": self.done, "outcome": self.outcome,
        }

    def score(self, steps: int, invalid: int, tokens: int) -> Dict[str, Any]:
        return score_warehouse(len(self.delivered), self.total, self.optimal_steps, steps, self.battery, invalid)
