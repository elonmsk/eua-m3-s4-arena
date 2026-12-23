"""Simulated environments of Agent Arena."""
from __future__ import annotations

from .base import Environment, ToolResult
from .ecommerce_manager import ECommerceManager
from .warehouse_robot import WarehouseRobot

ENVIRONMENTS = {WarehouseRobot.id: WarehouseRobot, ECommerceManager.id: ECommerceManager}


def make_env(env_id: str, scenario: str, tool_level: str = "V1", guardrails=None, seed: int = 42) -> Environment:
    if env_id not in ENVIRONMENTS:
        raise ValueError(f"Unknown environment: {env_id}")
    return ENVIRONMENTS[env_id](scenario, tool_level, guardrails, seed)
