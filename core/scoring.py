"""Scoring rules (0-100): Mission 50 + Efficiency 30 + Reliability 20.

Hardware speed is never scored, so laptops of different power compete fairly.
"""
from __future__ import annotations

from typing import Any, Dict

# Net profit that earns the full 30 profit points.
PROFIT_TARGETS = {"sprint_6d": 1500.0, "full_30d": 9000.0}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def reliability_points(invalid: int) -> float:
    return float(max(0, 20 - 4 * invalid))


def _pack(mission: float, efficiency: float, reliability: float, details: Dict[str, Any]) -> Dict[str, Any]:
    mission, efficiency, reliability = round(mission, 1), round(efficiency, 1), round(reliability, 1)
    return {"mission": mission, "efficiency": efficiency, "reliability": reliability,
            "total": round(mission + efficiency + reliability, 1), "details": details}


def score_warehouse(delivered: int, total: int, optimal_steps: int, steps: int,
                    battery: int, invalid: int) -> Dict[str, Any]:
    done = delivered / total if total else 0.0
    ratio = clamp(optimal_steps / steps) if steps else 0.0
    # Efficiency only counts for work actually delivered: giving up early earns nothing.
    path_points = 25 * ratio * done
    battery_points = 5 * clamp(battery / 100) * done
    return _pack(50 * done, path_points + battery_points, reliability_points(invalid), {
        "delivered": f"{delivered}/{total}", "optimal_steps": optimal_steps, "actual_steps": steps,
        "path_points": round(path_points, 1), "battery_points": round(battery_points, 1),
        "invalid_or_blocked": invalid,
    })


def score_ecommerce(scenario: str, profit: float, satisfaction: float, bankrupt: bool,
                    days_done: int, days_total: int, prolonged_stockouts: int,
                    tool_calls: int, tokens: int, invalid: int) -> Dict[str, Any]:
    progress = clamp(days_done / days_total)
    profit_points = 30 * clamp(profit / PROFIT_TARGETS[scenario])
    # Full marks at 85% satisfaction or more, falling to zero at 60%.
    satisfaction_points = 20 * clamp((satisfaction - 60) / 25) * progress
    if bankrupt:
        profit_points = satisfaction_points = 0.0
    stock_points = 15 * clamp(1 - 5 * prolonged_stockouts / (3 * max(1, days_done))) * progress
    calls_per_day = tool_calls / max(1, days_done)
    tokens_per_day = tokens / max(1, days_done)
    call_points = 10 * clamp((10 - calls_per_day) / 6) * progress      # full at <= 4 calls/day
    token_points = 5 * clamp((12000 - tokens_per_day) / 9000) * progress  # full at <= 3000 tokens/day
    if days_done == 0:
        stock_points = call_points = token_points = 0.0
    return _pack(profit_points + satisfaction_points, stock_points + call_points + token_points,
                 reliability_points(invalid), {
                     "net_profit": round(profit, 2), "satisfaction": round(satisfaction, 1), "bankrupt": bankrupt,
                     "profit_points": round(profit_points, 1),
                     "satisfaction_points": round(satisfaction_points, 1),
                     "stock_points": round(stock_points, 1), "call_points": round(call_points, 1),
                     "token_points": round(token_points, 1), "prolonged_stockouts": prolonged_stockouts,
                     "calls_per_day": round(calls_per_day, 1), "tokens_per_day": round(tokens_per_day),
                     "invalid_or_blocked": invalid,
                 })
