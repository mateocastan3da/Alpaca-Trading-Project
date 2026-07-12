from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from execution.order_manager import (
    OrderManager,
    OrderResult,
)
from risk.position_sizing import (
    PositionSizeResult,
    calculate_position_size,
)
from risk.risk_manager import check_new_position
from utils.logger import setup_logger


logger = setup_logger("trading_service")


@dataclass(frozen=True)
class TradeDecision:
    """
    Result of evaluating and possibly submitting one trade.
    """

    approved: bool
    reason: str
    symbol: str
    sizing: PositionSizeResult | None
    order: OrderResult | None


class TradingService:
    """
    Connects strategy signals, risk controls, and Alpaca execution.
    """

    def __init__(self) -> None:
        self.order_manager = OrderManager()

    def evaluate_buy(
        self,
        symbol: str,
        entry_price: float,
        atr: float,
        submit_order: bool = False,
    ) -> TradeDecision:
        """
        Evaluate a possible buy and optionally submit the paper order.

        submit_order defaults to False to prevent accidental orders.
        """

        account = (
            self.order_manager.get_account_summary()
        )

        if account["trading_blocked"]:
            return TradeDecision(
                approved=False,
                reason="Trading is blocked on the Alpaca account.",
                symbol=symbol.upper(),
                sizing=None,
                order=None,
            )

        account_equity = float(
            account["equity"]
        )

        sizing = calculate_position_size(
            symbol=symbol,
            account_equity=account_equity,
            entry_price=entry_price,
            atr=atr,
        )

        current_positions = (
            self.order_manager.get_positions()
        )

        open_position_values = {
            position["symbol"]: abs(
                float(position["market_value"])
            )
            for position in current_positions
        }

        risk_check = check_new_position(
            symbol=symbol,
            account_equity=account_equity,
            proposed_position_value=sizing.position_value,
            open_positions=open_position_values,
        )

        if not risk_check.approved:
            return TradeDecision(
                approved=False,
                reason=risk_check.reason,
                symbol=symbol.upper(),
                sizing=sizing,
                order=None,
            )

        if sizing.position_value > account["cash"]:
            return TradeDecision(
                approved=False,
                reason=(
                    "The proposed position exceeds "
                    "the available account cash."
                ),
                symbol=symbol.upper(),
                sizing=sizing,
                order=None,
            )

        if not submit_order:
            return TradeDecision(
                approved=True,
                reason=(
                    "Trade passed all checks. "
                    "No order submitted because submit_order=False."
                ),
                symbol=symbol.upper(),
                sizing=sizing,
                order=None,
            )

        order = self.order_manager.submit_buy_order(
            symbol=symbol,
            quantity=sizing.final_quantity,
        )

        logger.info(
            (
                "Approved paper trade submitted for %s | "
                "Quantity: %s"
            ),
            symbol.upper(),
            sizing.final_quantity,
        )

        return TradeDecision(
            approved=True,
            reason="Trade approved and paper order submitted.",
            symbol=symbol.upper(),
            sizing=sizing,
            order=order,
        )

    def close_position(
        self,
        symbol: str,
        submit_order: bool = False,
    ) -> TradeDecision:
        """
        Evaluate closing an existing position.

        submit_order defaults to False.
        """

        position = (
            self.order_manager.get_position(symbol)
        )

        if position is None:
            return TradeDecision(
                approved=False,
                reason=f"No position exists in {symbol.upper()}.",
                symbol=symbol.upper(),
                sizing=None,
                order=None,
            )

        quantity = int(
            abs(float(position["quantity"]))
        )

        if not submit_order:
            return TradeDecision(
                approved=True,
                reason=(
                    f"Position contains {quantity} shares. "
                    "No sell order submitted because submit_order=False."
                ),
                symbol=symbol.upper(),
                sizing=None,
                order=None,
            )

        order = (
            self.order_manager.submit_sell_order(
                symbol=symbol,
                quantity=quantity,
            )
        )

        return TradeDecision(
            approved=True,
            reason="Paper sell order submitted.",
            symbol=symbol.upper(),
            sizing=None,
            order=order,
        )

    def system_snapshot(self) -> dict[str, Any]:
        """
        Return account, order, and position information for the UI.
        """

        return {
            "account": (
                self.order_manager.get_account_summary()
            ),
            "positions": (
                self.order_manager.get_positions()
            ),
            "open_orders": [
                order.__dict__
                for order in (
                    self.order_manager.get_open_orders()
                )
            ],
        }