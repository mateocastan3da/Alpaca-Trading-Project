from __future__ import annotations

from dataclasses import dataclass
from math import floor

from config import settings
from utils.logger import setup_logger


logger = setup_logger("position_sizing")


@dataclass(frozen=True)
class PositionSizeResult:
    """
    Stores the result of the position-sizing calculation.
    """

    symbol: str
    account_equity: float
    entry_price: float
    atr: float

    risk_budget: float
    stop_distance: float

    shares_by_risk: int
    shares_by_position_cap: int
    final_quantity: int

    position_value: float
    position_pct: float

    stop_price: float
    target_price: float
    estimated_loss_at_stop: float
    estimated_profit_at_target: float


def calculate_position_size(
    symbol: str,
    account_equity: float,
    entry_price: float,
    atr: float,
) -> PositionSizeResult:
    """
    Calculate position size using volatility-based risk sizing and
    a maximum position cap.

    The final quantity is the smaller of:

    1. Shares permitted by the risk budget.
    2. Shares permitted by the maximum position cap.
    """

    if not symbol:
        raise ValueError("A symbol is required.")

    if account_equity <= 0:
        raise ValueError(
            "Account equity must be greater than zero."
        )

    if entry_price <= 0:
        raise ValueError(
            "Entry price must be greater than zero."
        )

    if atr <= 0:
        raise ValueError(
            "ATR must be greater than zero."
        )

    risk_budget = (
        account_equity
        * settings.risk_per_trade
    )

    stop_distance = (
        atr
        * settings.stop_atr_multiple
    )

    shares_by_risk = floor(
        risk_budget / stop_distance
    )

    max_position_value = (
        account_equity
        * settings.max_position_pct
    )

    shares_by_position_cap = floor(
        max_position_value / entry_price
    )

    final_quantity = min(
        shares_by_risk,
        shares_by_position_cap,
    )

    if final_quantity < 1:
        raise ValueError(
            f"Calculated quantity for {symbol} is below one share."
        )

    position_value = (
        final_quantity
        * entry_price
    )

    position_pct = (
        position_value / account_equity
    )

    stop_price = max(
        0.01,
        entry_price - stop_distance,
    )

    target_distance = (
        atr
        * settings.target_atr_multiple
    )

    target_price = (
        entry_price + target_distance
    )

    estimated_loss_at_stop = (
        final_quantity
        * (entry_price - stop_price)
    )

    estimated_profit_at_target = (
        final_quantity
        * (target_price - entry_price)
    )

    result = PositionSizeResult(
        symbol=symbol.upper(),
        account_equity=account_equity,
        entry_price=entry_price,
        atr=atr,
        risk_budget=risk_budget,
        stop_distance=stop_distance,
        shares_by_risk=shares_by_risk,
        shares_by_position_cap=shares_by_position_cap,
        final_quantity=final_quantity,
        position_value=position_value,
        position_pct=position_pct,
        stop_price=stop_price,
        target_price=target_price,
        estimated_loss_at_stop=estimated_loss_at_stop,
        estimated_profit_at_target=estimated_profit_at_target,
    )

    logger.info(
        (
            "Position size calculated for %s | "
            "Quantity: %s | "
            "Position value: $%.2f | "
            "Stop: $%.2f | "
            "Target: $%.2f"
        ),
        result.symbol,
        result.final_quantity,
        result.position_value,
        result.stop_price,
        result.target_price,
    )

    return result