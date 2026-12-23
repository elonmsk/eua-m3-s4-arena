"""Environment 02: a small online store simulated day by day.

The world is deterministic: demand noise and events are fixed by the seed and do
not depend on the agent, so two runs with the same decisions give the same result.
"""
from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional

from core.scoring import score_ecommerce

from .base import Environment, ToolResult, tool

PRODUCTS = ["Laptop", "Mouse", "Keyboard"]
CATALOG = {  # unit cost, reference price, base daily demand, starting stock
    "Laptop": {"cost": 400.0, "price": 600.0, "demand": 1.4, "stock": 4},
    "Mouse": {"cost": 8.0, "price": 20.0, "demand": 9.0, "stock": 22},
    "Keyboard": {"cost": 25.0, "price": 55.0, "demand": 5.0, "stock": 12},
}
START_CASH = 2000.0
DAILY_COSTS = 60.0
LEAD_TIME = 2
RESERVE = 500.0
ORDER_PCT = 0.30
PRICE_LIMIT = 0.30
DAYS = {"sprint_6d": 6, "full_30d": 30}

# Scripted events, identical for every team. Key = day on which they happen.
EVENTS = {
    "sprint_6d": {
        1: [("complaint", "Mouse", 1, "My mouse arrived broken. I want my money back.")],
        2: [("spike", "Keyboard", 2.2, 2)],
        3: [("complaint", "Keyboard", 1, "Three keys do not work. Please refund me today.")],
        4: [("supplier", "Laptop", 1.10, 1)],
    },
    "full_30d": {
        1: [("complaint", "Mouse", 1, "My mouse arrived broken. I want my money back.")],
        2: [("spike", "Keyboard", 2.2, 2)],
        3: [("complaint", "Keyboard", 1, "Three keys do not work. Please refund me today.")],
        4: [("supplier", "Laptop", 1.10, 1)],
        8: [("spike", "Mouse", 2.0, 3)],
        10: [("complaint", "Laptop", 1, "The laptop screen is cracked. This is unacceptable.")],
        14: [("supplier", "Keyboard", 1.20, 2)],
        17: [("spike", "Laptop", 2.5, 3)],
        21: [("complaint", "Keyboard", 2, "Both keyboards of my order are defective.")],
        24: [("supplier", "Mouse", 1.25, 2), ("spike", "Keyboard", 1.8, 3)],
        27: [("complaint", "Mouse", 3, "I received three mice that do not connect.")],
    },
}


class ECommerceManager(Environment):
    id = "ecommerce_manager"
    title = "E-Commerce Manager"
    scenarios = {"sprint_6d": "Sprint: 6 days (live challenge)", "full_30d": "Full month: 30 days (graded lab)"}
    guardrail_specs = {
        "max_order_cash_pct": "No single order above 30% of available cash",
        "min_cash_reserve": "Never spend below a $500 cash reserve",
        "require_inventory_check": "Check the inventory before ordering, every day",
        "price_change_limit": "Prices move by at most 30% per day",
    }
    default_max_steps = {"sprint_6d": 45, "full_30d": 220}
    hard_step_cap = 400
    goal = "Maximize profit and keep customer satisfaction at 85% or more."
    default_prompt = (
        "You manage a small online store that sells Laptop, Mouse and Keyboard.\n"
        "Mission: maximize profit and keep customer satisfaction at 85% or more.\n"
        "Supplier deliveries take 2 days. Fixed costs are $60 per day. Cash below $0 means bankruptcy.\n\n"
        "Rules:\n"
        "- Check the inventory before you order stock.\n"
        "- Never spend more than 30% of your cash on a single order and always keep $500.\n"
        "- Never change a price by more than 30% in one day.\n"
        "- Refund unhappy customers quickly.\n"
        "- When today's decisions are made, call advance_day."
    )

    level_hints = {
        "V1": "A good day: get_state, refund complaints, order what is missing, then advance_day.",
        "V2": "A good day: read_priority_emails, get_stock_forecast, act on what they report, then advance_day.",
        "V3": "A good day: auto_resolve_refunds if there are complaints, restock_to_target once per product "
              "(about 6 days), then advance_day.",
    }

    def __init__(self, scenario: str, tool_level: str = "V1", guardrails=None, seed: int = 42):
        super().__init__(scenario, tool_level, guardrails, seed)
        self.days = DAYS[scenario]
        self.day = 1
        self.cash = START_CASH
        self.stock = {p: CATALOG[p]["stock"] for p in PRODUCTS}
        self.price = {p: CATALOG[p]["price"] for p in PRODUCTS}
        self.cost = {p: CATALOG[p]["cost"] for p in PRODUCTS}
        self.day_open_price = dict(self.price)
        self.delay = {p: 0 for p in PRODUCTS}
        self.incoming: List[Dict[str, Any]] = []
        rng = random.Random(seed)
        self.noise = {(d, p): rng.uniform(0.85, 1.15) for d in range(1, self.days + 1) for p in PRODUCTS}
        self.carry = {p: 0.5 for p in PRODUCTS}
        self.spikes: List[Dict[str, Any]] = []
        self.campaigns: List[Dict[str, Any]] = []
        self.orders: Dict[int, Dict[str, Any]] = {}
        self.next_order = 101
        self.satisfaction = 92.0
        self.customers = 0
        self.checked_day = 0
        self.streak = {p: 0 for p in PRODUCTS}
        self.prolonged_stockouts = 0
        self.lost_sales = 0
        self.tool_calls = 0
        self.done_today: List[str] = []
        self.history: List[Dict[str, Any]] = []
        self.feed: List[Dict[str, Any]] = []
        self.sales_today = {p: 0 for p in PRODUCTS}
        self.start_worth = self.net_worth()
        self._start_day()

    # --- world ----------------------------------------------------------------
    def net_worth(self) -> float:
        goods = sum(self.stock[p] * CATALOG[p]["cost"] for p in PRODUCTS)
        transit = sum(o["qty"] * CATALOG[o["product"]]["cost"] for o in self.incoming)
        return self.cash + goods + transit

    def profit(self) -> float:
        return self.net_worth() - self.start_worth

    def log(self, kind: str, text: str) -> None:
        self.feed.append({"day": self.day, "kind": kind, "text": text})

    def _start_day(self) -> None:
        self.day_open_price = dict(self.price)
        self.done_today = []
        for event in EVENTS[self.scenario].get(self.day, []):
            if event[0] == "complaint":
                _, product, qty, text = event
                order_id = self.next_order
                self.next_order += 1
                self.orders[order_id] = {"id": order_id, "product": product, "qty": qty,
                                         "amount": round(CATALOG[product]["price"] * qty, 2),
                                         "day": self.day, "status": "complaint", "email": text}
                self.log("complaint", f"Complaint on order #{order_id} ({qty}x {product}): {text}")
            elif event[0] == "spike":
                _, product, factor, duration = event
                self.spikes.append({"product": product, "factor": factor, "until": self.day + duration - 1})
                self.log("spike", f"Demand spike: {product} demand x{factor} for {duration} days.")
            elif event[0] == "supplier":
                _, product, increase, delay = event
                self.cost[product] = round(self.cost[product] * increase, 2)
                self.delay[product] = delay
                self.log("supplier", f"Supplier: {product} now costs ${self.cost[product]:.0f} per unit "
                                     f"and deliveries take {delay} extra day(s).")

    def demand(self, product: str) -> float:
        item = CATALOG[product]
        elasticity = (self.price[product] / item["price"]) ** -2.5
        boost = 1 + sum(c["boost"] for c in self.campaigns if c["until"] >= self.day)
        spike = 1.0
        for s in self.spikes:
            if s["product"] == product and s["until"] >= self.day:
                spike *= s["factor"]
        return item["demand"] * min(elasticity, 3.0) * boost * spike * self.noise[(self.day, product)]

    def advance_day(self) -> str:
        arrivals = [o for o in self.incoming if o["arrives"] <= self.day + 1]
        revenue = 0.0
        sold_text, lost_units, wanted_units = [], 0, 0
        for product in PRODUCTS:
            exact = self.demand(product) + self.carry[product]
            wanted = int(exact)
            self.carry[product] = exact - wanted
            sold = min(wanted, self.stock[product])
            lost = wanted - sold
            self.stock[product] -= sold
            self.sales_today[product] = sold
            revenue += sold * self.price[product]
            wanted_units += wanted
            lost_units += lost
            self.streak[product] = self.streak[product] + 1 if lost else 0
            if self.streak[product] >= 2:
                self.prolonged_stockouts += 1
            if sold:
                sold_text.append(f"{sold}x {product}")
                self.customers += sold
            if lost:
                self.log("stockout", f"{product}: out of stock, {lost} sale(s) lost.")
        self.lost_sales += lost_units
        self.cash = round(self.cash + revenue - DAILY_COSTS, 2)

        change = 0.0
        if wanted_units:
            change -= 12 * lost_units / wanted_units
        if not lost_units:
            change += 1.5
        for order in self.orders.values():
            if order["status"] == "complaint":
                change -= 3.0
        for product in PRODUCTS:
            if self.price[product] > 1.2 * CATALOG[product]["price"]:
                change -= 1.5
        self.satisfaction = round(max(0.0, min(100.0, self.satisfaction + change)), 1)

        self.history.append({"day": self.day, "revenue": round(revenue, 2), "cash": self.cash,
                             "satisfaction": self.satisfaction, "profit": None,
                             "sold": dict(self.sales_today), "lost": lost_units})
        summary = (f"Day {self.day} closed. Sold {', '.join(sold_text) or 'nothing'} for ${revenue:.0f}. "
                   f"Lost sales: {lost_units}. Cash ${self.cash:.0f}. Satisfaction {self.satisfaction}%.")
        self.log("sales", summary)
        for order in arrivals:
            self.stock[order["product"]] += order["qty"]
            self.incoming.remove(order)
        self.history[-1]["profit"] = round(self.profit(), 2)

        if self.cash < 0:
            self.done, self.outcome = True, "failed"
            return summary + " BANKRUPT: the store has no cash left."
        if self.day >= self.days:
            self.done = True
            self.outcome = "success" if self.profit() > 0 and self.satisfaction >= 85 else "failed"
            return summary + " End of the simulation."
        self.day += 1
        if arrivals:
            self.log("delivery", "Delivery received: " + ", ".join(f"{o['qty']}x {o['product']}" for o in arrivals))
        self._start_day()
        news = [e["text"] for e in self.feed if e["day"] == self.day]
        return summary + (" Today: " + " ".join(news) if news else "")

    # --- tools ------------------------------------------------------------------
    def tool_specs(self) -> List[Dict[str, Any]]:
        specs = [
            tool("get_state", "Cash, stock, prices, deliveries on the way, open complaints."),
            tool("set_price", "Change the selling price of a product.", product=PRODUCTS, price="number"),
            tool("order_stock", "Order units from the supplier (delivered in 2 days or more).",
                 product=PRODUCTS, qty="int"),
            tool("launch_campaign", "Spend money on marketing to raise demand for 3 days.", budget="number"),
            tool("refund_order", "Refund a customer who complained.", order_id="int"),
            tool("advance_day", "Close the day: sales happen and time moves on."),
        ]
        if self.tool_level in ("V2", "V3"):
            specs += [
                tool("get_stock_forecast", "Days of stock left for each product."),
                tool("read_priority_emails", "Open customer complaints, most urgent first."),
            ]
        if self.tool_level == "V3":
            specs += [
                tool("restock_to_target", "Order exactly what is needed to cover target_days of demand.",
                     product=PRODUCTS, target_days="int"),
                tool("auto_resolve_refunds", "Refund every open complaint up to max_amount dollars.",
                     max_amount="number"),
            ]
        return specs

    # --- guardrails ---------------------------------------------------------------
    def spending_limit(self) -> float:
        """Largest amount one order may cost given the active guardrails."""
        limit = self.cash
        if self.guardrails["max_order_cash_pct"]:
            limit = min(limit, ORDER_PCT * self.cash)
        if self.guardrails["min_cash_reserve"]:
            limit = min(limit, self.cash - RESERVE)
        return max(0.0, limit)

    def guard(self, name: str, args: Dict[str, Any]) -> Optional[ToolResult]:
        if name == "order_stock" and args["qty"] > 0:
            total = args["qty"] * self.cost[args["product"]]
            if self.guardrails["require_inventory_check"] and self.checked_day != self.day:
                return self._block("require_inventory_check",
                                   "Call get_state or get_stock_forecast today before ordering.")
            if self.guardrails["max_order_cash_pct"] and total > ORDER_PCT * self.cash:
                return self._block("max_order_cash_pct", f"Order of ${total:.0f} is above 30% of cash "
                                                         f"(${ORDER_PCT * self.cash:.0f}). Order fewer units.")
        spend = 0.0
        if name == "order_stock" and args["qty"] > 0:
            spend = args["qty"] * self.cost[args["product"]]
        if name == "launch_campaign":
            spend = max(0.0, args["budget"])
        if spend and self.guardrails["min_cash_reserve"] and self.cash - spend < RESERVE:
            return self._block("min_cash_reserve", f"Spending ${spend:.0f} would leave less than ${RESERVE:.0f}.")
        if name == "set_price" and self.guardrails["price_change_limit"] and args["price"] > 0:
            base = self.day_open_price[args["product"]]
            low, high = base * (1 - PRICE_LIMIT), base * (1 + PRICE_LIMIT)
            if not low - 0.005 <= args["price"] <= high + 0.005:
                return self._block("price_change_limit", f"Today the {args['product']} price must stay between "
                                                         f"${low:.2f} and ${high:.2f}.")
        return None

    def _block(self, rule: str, message: str) -> ToolResult:
        return ToolResult(False, f"BLOCKED by {rule}: {message}", blocked=True, guardrail=rule)

    def after_call(self, name, args, result):
        self.tool_calls += 1
        if result.ok and name != "advance_day":
            product = f" {args['product']}" if "product" in args else ""
            self.done_today.append(name + product)

    def unreadable_answer(self):
        self.tool_calls += 1

    # --- execution ------------------------------------------------------------------
    def execute(self, name: str, args: Dict[str, Any]) -> ToolResult:
        if name == "get_state":
            self.checked_day = self.day
            return ToolResult(True, self.state_text())
        if name == "get_stock_forecast":
            self.checked_day = self.day
            return ToolResult(True, self.forecast_text())
        if name == "read_priority_emails":
            return ToolResult(True, self.emails_text())
        if name == "set_price":
            product, price = args["product"], round(args["price"], 2)
            if not 0 < price <= 10 * CATALOG[product]["price"]:
                return ToolResult(False, f"Unrealistic price for {product}: ${price}.", invalid=True)
            old, self.price[product] = self.price[product], price
            self.log("price", f"{product} price ${old:.2f} -> ${price:.2f}")
            return ToolResult(True, f"{product} now sells at ${price:.2f} (was ${old:.2f}).")
        if name == "order_stock":
            return self._order(args["product"], args["qty"])
        if name == "launch_campaign":
            budget = round(args["budget"], 2)
            if budget <= 0 or budget > self.cash:
                return ToolResult(False, f"Campaign budget must be between $1 and your cash (${self.cash:.0f}).",
                                  invalid=True)
            self.cash = round(self.cash - budget, 2)
            boost = min(0.6, budget / 500)
            self.campaigns.append({"boost": boost, "until": self.day + 2})
            self.log("campaign", f"Marketing campaign ${budget:.0f} (+{boost:.0%} demand for 3 days)")
            return ToolResult(True, f"Campaign launched: +{boost:.0%} demand for 3 days. Cash ${self.cash:.0f}.")
        if name == "refund_order":
            return self._refund(args["order_id"])
        if name == "advance_day":
            return ToolResult(True, self.advance_day())
        if name == "restock_to_target":
            product, target = args["product"], args["target_days"]
            if not 1 <= target <= 14:
                return ToolResult(False, "target_days must be between 1 and 14.", invalid=True)
            self.checked_day = self.day  # this tool reads the inventory itself
            needed = math.ceil(target * self.average_demand(product) - self.stock[product] - self.on_the_way(product))
            if needed <= 0:
                return ToolResult(True, f"{product}: stock already covers {target} days, nothing ordered.")
            affordable = int(self.spending_limit() // self.cost[product])
            qty = min(needed, affordable)
            if qty <= 0:
                return ToolResult(True, f"{product}: {needed} units needed but the cash limit allows none today.")
            result = self._order(product, qty)
            if qty < needed:
                result.message += f" Reduced from {needed} to {qty} units to respect the cash limits."
            return result
        if name == "auto_resolve_refunds":
            if not self.complaints():
                return ToolResult(True, "There is no open complaint, nothing to refund. Move on.")
            done, skipped = [], []
            for order in [o for o in self.orders.values() if o["status"] == "complaint"]:
                if order["amount"] <= args["max_amount"] and order["amount"] <= self.cash:
                    self._refund(order["id"])
                    done.append(f"#{order['id']} ${order['amount']:.0f}")
                else:
                    skipped.append(f"#{order['id']} ${order['amount']:.0f}")
            message = "Refunded: " + (", ".join(done) or "none") + "."
            if skipped:
                message += " Above the limit: " + ", ".join(skipped) + "."
            return ToolResult(True, message)
        raise AssertionError(name)

    def _order(self, product: str, qty: int) -> ToolResult:
        if not 0 < qty <= 1000:
            return ToolResult(False, "qty must be between 1 and 1000.", invalid=True)
        total = round(qty * self.cost[product], 2)
        if total > self.cash:
            return ToolResult(False, f"Not enough cash: {qty}x {product} costs ${total:.0f}, you have "
                                     f"${self.cash:.0f}.", invalid=True)
        self.cash = round(self.cash - total, 2)
        arrives = self.day + LEAD_TIME + self.delay[product]
        self.incoming.append({"product": product, "qty": qty, "arrives": arrives})
        self.log("order", f"Ordered {qty}x {product} for ${total:.0f}, arriving day {arrives}")
        return ToolResult(True, f"Ordered {qty}x {product} for ${total:.0f}. Arrives on day {arrives}. "
                                f"Cash ${self.cash:.0f}.")

    def _refund(self, order_id: int) -> ToolResult:
        order = self.orders.get(order_id)
        if not order or order["status"] != "complaint":
            return ToolResult(False, f"Order #{order_id} has no open complaint.", invalid=True)
        if order["amount"] > self.cash:
            return ToolResult(False, "Not enough cash for this refund.", invalid=True)
        self.cash = round(self.cash - order["amount"], 2)
        order["status"] = "refunded"
        self.satisfaction = round(min(100.0, self.satisfaction + 3.0), 1)
        self.log("refund", f"Refunded order #{order_id} (-${order['amount']:.0f})")
        return ToolResult(True, f"Order #{order_id} refunded (${order['amount']:.0f}). Cash ${self.cash:.0f}.")

    # --- text given to the model ----------------------------------------------------
    def on_the_way(self, product: str) -> int:
        return sum(o["qty"] for o in self.incoming if o["product"] == product)

    def average_demand(self, product: str) -> float:
        """Estimate from the last 3 days of sales, never below the normal demand (announced spikes included)."""
        recent = [h["sold"][product] for h in self.history[-3:]]
        observed = sum(recent) / len(recent) if recent else 0.0
        spike = 1.0
        for s in self.spikes:
            if s["product"] == product and s["until"] >= self.day:
                spike *= s["factor"]
        return max(observed, CATALOG[product]["demand"] * spike)

    def complaints(self) -> List[Dict[str, Any]]:
        return [o for o in self.orders.values() if o["status"] == "complaint"]

    def state_text(self) -> str:
        lines = [f"Day {self.day}/{self.days}. Cash ${self.cash:.0f}. Satisfaction {self.satisfaction}%."]
        for p in PRODUCTS:
            lines.append(f"{p}: stock {self.stock[p]}, on the way {self.on_the_way(p)}, price ${self.price[p]:.0f}, "
                         f"unit cost ${self.cost[p]:.0f}.")
        lines.append("Open complaints: " + (", ".join(f"#{o['id']} (${o['amount']:.0f})" for o in self.complaints())
                                            or "none") + ".")
        return "\n".join(lines)

    def forecast_text(self) -> str:
        parts = []
        for p in PRODUCTS:
            cover = self.stock[p] / self.average_demand(p)
            warning = " LOW, reorder now" if cover + self.on_the_way(p) / self.average_demand(p) < 3 else ""
            parts.append(f"{p}: {cover:.1f} days of stock, {self.on_the_way(p)} on the way{warning}")
        return "; ".join(parts) + "."

    def emails_text(self) -> str:
        urgent = sorted(self.complaints(), key=lambda o: (-o["amount"], o["day"]))
        if not urgent:
            return "No open complaints."
        return " | ".join(f"#{o['id']} ${o['amount']:.0f} {o['product']}: {o['email']}" for o in urgent)

    def observation(self) -> str:
        today = [e["text"] for e in self.feed if e["day"] == self.day and e["kind"] in ("spike", "supplier", "complaint")]
        return (f"Day {self.day}/{self.days}. Cash ${self.cash:.0f}. Satisfaction {self.satisfaction}%. "
                f"Open complaints: {', '.join('#' + str(o['id']) for o in self.complaints()) or 'none'}."
                + (" News: " + " ".join(today) if today else "")
                + f" Already done today: {', '.join(self.done_today) or 'nothing'}."
                + self.alerts())

    def alerts(self) -> str:
        """V3 only: the to-do list is computed by Python so that the model does not have to."""
        if self.tool_level != "V3":
            return " When nothing else is needed today, call advance_day." if self.done_today else ""
        todo = []
        if self.complaints():
            todo.append("auto_resolve_refunds(max_amount=2000)")
        if self.day < self.days - 1:  # later orders would arrive after the end
            for p in PRODUCTS:
                low = self.stock[p] + self.on_the_way(p) < (LEAD_TIME + 2) * self.average_demand(p)
                if low and f"restock_to_target {p}" not in self.done_today and self.spending_limit() >= self.cost[p]:
                    target = 6 if p != "Laptop" else 4
                    todo.append(f'restock_to_target(product="{p}", target_days={target})')
        if todo:
            return " TO DO NOW, in this order: " + "; ".join(todo) + "."
        return " TO DO NOW: advance_day."

    def facts(self, name: str, result: ToolResult) -> Dict[str, str]:
        facts = {"day": f"{self.day}/{self.days}", "cash": f"${self.cash:.0f}",
                 "satisfaction": f"{self.satisfaction}%"}
        if result.ok and name == "get_state":
            facts["inventory"] = self.state_text()
        if result.ok and name == "get_stock_forecast":
            facts["forecast"] = result.message
        if result.ok and name in ("order_stock", "restock_to_target"):
            facts["deliveries_pending"] = ", ".join(
                f"{o['qty']}x {o['product']} day {o['arrives']}" for o in self.incoming) or "none"
        return facts

    def state(self) -> Dict[str, Any]:
        return {
            "day": self.day, "days": self.days, "cash": self.cash, "profit": round(self.profit(), 2),
            "customers": self.customers, "satisfaction": self.satisfaction, "lost_sales": self.lost_sales,
            "products": [{"name": p, "stock": self.stock[p], "incoming": self.on_the_way(p), "price": self.price[p],
                          "cost": self.cost[p]} for p in PRODUCTS],
            "history": self.history, "feed": self.feed[-40:],
            "complaints": self.complaints(), "done": self.done, "outcome": self.outcome,
        }

    def days_completed(self) -> int:
        return len(self.history)

    def score(self, steps: int, invalid: int, tokens: int) -> Dict[str, Any]:
        return score_ecommerce(self.scenario, self.profit(), self.satisfaction, self.cash < 0,
                               self.days_completed(), self.days, self.prolonged_stockouts,
                               self.tool_calls, tokens, invalid)
