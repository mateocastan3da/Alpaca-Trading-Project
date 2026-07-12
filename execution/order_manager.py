from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import (
    OrderSide,
    QueryOrderStatus,
    TimeInForce,
)
from alpaca.trading.requests import (
    GetOrdersRequest,
    MarketOrderRequest,
)

from config import settings
from utils.logger import setup_logger


logger = setup_logger("order_manager")


@dataclass(frozen=True)
class OrderResult:
    """
    Simplified representation of an Alpaca order.
    """

    order_id: str
    client_order_id: str
    symbol: str
    side: str
    quantity: float
    status: str
    order_type: str
    submitted_at: str | None
    filled_at: str | None
    filled_quantity: float
    filled_average_price: float | None


class OrderManager:
    """
    Handles Alpaca paper-trading orders and positions.

    This class must only be used with paper_trading=True.
    """

    def __init__(self) -> None:
        settings.validate_api_keys()

        if not settings.paper_trading:
            raise ValueError(
                "Paper trading must remain enabled for this project."
            )

        self.client = TradingClient(
            api_key=settings.alpaca_api_key,
            secret_key=settings.alpaca_secret_key,
            paper=True,
        )

        logger.info(
            "Alpaca paper-trading client initialized."
        )

    def get_account_summary(self) -> dict[str, Any]:
        """
        Retrieve basic paper-account information.
        """

        try:
            account = self.client.get_account()

        except Exception as error:
            logger.exception(
                "Could not retrieve Alpaca account information."
            )

            raise RuntimeError(
                "Failed to retrieve Alpaca paper-account information."
            ) from error

        return {
            "status": str(account.status),
            "cash": float(account.cash),
            "equity": float(account.equity),
            "portfolio_value": float(account.portfolio_value),
            "buying_power": float(account.buying_power),
            "trading_blocked": bool(account.trading_blocked),
            "account_blocked": bool(account.account_blocked),
            "pattern_day_trader": bool(account.pattern_day_trader),
        }

    def get_open_orders(
        self,
        symbol: str | None = None,
    ) -> list[OrderResult]:
        """
        Retrieve currently open orders.

        Optionally filter by symbol.
        """

        request = GetOrdersRequest(
            status=QueryOrderStatus.OPEN,
            symbols=[symbol.upper()] if symbol else None,
        )

        try:
            orders = self.client.get_orders(
                filter=request
            )

        except Exception as error:
            logger.exception(
                "Could not retrieve open orders."
            )

            raise RuntimeError(
                "Failed to retrieve open Alpaca orders."
            ) from error

        return [
            self._convert_order(order)
            for order in orders
        ]

    def has_open_order(
        self,
        symbol: str,
    ) -> bool:
        """
        Return True when the symbol already has an open order.
        """

        open_orders = self.get_open_orders(
            symbol=symbol
        )

        return len(open_orders) > 0

    def submit_market_order(
        self,
        symbol: str,
        quantity: int,
        side: str,
    ) -> OrderResult:
        """
        Submit a paper market order.

        Parameters
        ----------
        symbol:
            Stock ticker.

        quantity:
            Whole-share quantity.

        side:
            Either "buy" or "sell".
        """

        normalized_symbol = symbol.upper().strip()
        normalized_side = side.lower().strip()

        if normalized_symbol not in settings.symbols:
            raise ValueError(
                f"{normalized_symbol} is not in the configured universe."
            )

        if quantity < 1:
            raise ValueError(
                "Order quantity must be at least one share."
            )

        if normalized_side not in {"buy", "sell"}:
            raise ValueError(
                "Order side must be either 'buy' or 'sell'."
            )

        if self.has_open_order(normalized_symbol):
            raise ValueError(
                f"{normalized_symbol} already has an open order."
            )

        order_side = (
            OrderSide.BUY
            if normalized_side == "buy"
            else OrderSide.SELL
        )

        order_request = MarketOrderRequest(
            symbol=normalized_symbol,
            qty=quantity,
            side=order_side,
            time_in_force=TimeInForce.DAY,
        )

        try:
            order = self.client.submit_order(
                order_data=order_request
            )

        except Exception as error:
            logger.exception(
                "Order submission failed for %s.",
                normalized_symbol,
            )

            raise RuntimeError(
                f"Failed to submit paper order for {normalized_symbol}."
            ) from error

        result = self._convert_order(order)

        logger.info(
            (
                "ORDER SUBMITTED | %s %s | "
                "Quantity: %s | Status: %s | Order ID: %s"
            ),
            normalized_side.upper(),
            normalized_symbol,
            quantity,
            result.status,
            result.order_id,
        )

        return result

    def submit_buy_order(
        self,
        symbol: str,
        quantity: int,
    ) -> OrderResult:
        """
        Submit a paper market buy order.
        """

        return self.submit_market_order(
            symbol=symbol,
            quantity=quantity,
            side="buy",
        )

    def submit_sell_order(
        self,
        symbol: str,
        quantity: int,
    ) -> OrderResult:
        """
        Submit a paper market sell order.
        """

        current_position = self.get_position(
            symbol=symbol
        )

        if current_position is None:
            raise ValueError(
                f"No open position exists in {symbol.upper()}."
            )

        available_quantity = abs(
            float(current_position["quantity"])
        )

        if quantity > available_quantity:
            raise ValueError(
                (
                    f"Cannot sell {quantity} shares of {symbol.upper()}. "
                    f"Current position contains "
                    f"{available_quantity:g} shares."
                )
            )

        return self.submit_market_order(
            symbol=symbol,
            quantity=quantity,
            side="sell",
        )

    def get_order(
        self,
        order_id: str,
    ) -> OrderResult:
        """
        Retrieve one order by Alpaca order ID.
        """

        try:
            order = self.client.get_order_by_id(
                order_id=UUID(order_id)
            )

        except ValueError as error:
            raise ValueError(
                "The supplied order ID is not a valid UUID."
            ) from error

        except Exception as error:
            logger.exception(
                "Could not retrieve order %s.",
                order_id,
            )

            raise RuntimeError(
                f"Failed to retrieve Alpaca order {order_id}."
            ) from error

        return self._convert_order(order)

    def cancel_order(
        self,
        order_id: str,
    ) -> None:
        """
        Cancel one open order by ID.
        """

        try:
            self.client.cancel_order_by_id(
                order_id=UUID(order_id)
            )

        except ValueError as error:
            raise ValueError(
                "The supplied order ID is not a valid UUID."
            ) from error

        except Exception as error:
            logger.exception(
                "Could not cancel order %s.",
                order_id,
            )

            raise RuntimeError(
                f"Failed to cancel Alpaca order {order_id}."
            ) from error

        logger.info(
            "ORDER CANCELED | Order ID: %s",
            order_id,
        )

    def cancel_all_open_orders(self) -> int:
        """
        Cancel every currently open paper order.

        Returns the number of cancellation responses received.
        """

        try:
            responses = self.client.cancel_orders()

        except Exception as error:
            logger.exception(
                "Could not cancel all open orders."
            )

            raise RuntimeError(
                "Failed to cancel all open Alpaca orders."
            ) from error

        count = len(responses)

        logger.info(
            "Requested cancellation of %s open orders.",
            count,
        )

        return count

    def get_positions(self) -> list[dict[str, Any]]:
        """
        Retrieve all open paper positions.
        """

        try:
            positions = self.client.get_all_positions()

        except Exception as error:
            logger.exception(
                "Could not retrieve Alpaca positions."
            )

            raise RuntimeError(
                "Failed to retrieve Alpaca paper positions."
            ) from error

        results: list[dict[str, Any]] = []

        for position in positions:
            results.append(
                {
                    "symbol": str(position.symbol),
                    "quantity": float(position.qty),
                    "side": str(position.side),
                    "average_entry_price": float(
                        position.avg_entry_price
                    ),
                    "current_price": float(
                        position.current_price
                    ),
                    "market_value": float(
                        position.market_value
                    ),
                    "cost_basis": float(
                        position.cost_basis
                    ),
                    "unrealized_pnl": float(
                        position.unrealized_pl
                    ),
                    "unrealized_pnl_pct": float(
                        position.unrealized_plpc
                    ),
                }
            )

        return results

    def get_position(
        self,
        symbol: str,
    ) -> dict[str, Any] | None:
        """
        Retrieve one current position.

        Returns None if the position does not exist.
        """

        normalized_symbol = symbol.upper().strip()

        positions = self.get_positions()

        for position in positions:
            if position["symbol"] == normalized_symbol:
                return position

        return None

    @staticmethod
    def _convert_order(
        order: Any,
    ) -> OrderResult:
        """
        Convert Alpaca's order model into a simpler internal object.
        """

        filled_average_price = (
            float(order.filled_avg_price)
            if order.filled_avg_price is not None
            else None
        )

        submitted_at = (
            order.submitted_at.isoformat()
            if order.submitted_at is not None
            else None
        )

        filled_at = (
            order.filled_at.isoformat()
            if order.filled_at is not None
            else None
        )

        return OrderResult(
            order_id=str(order.id),
            client_order_id=str(order.client_order_id),
            symbol=str(order.symbol),
            side=str(order.side),
            quantity=float(order.qty or 0),
            status=str(order.status),
            order_type=str(order.type),
            submitted_at=submitted_at,
            filled_at=filled_at,
            filled_quantity=float(order.filled_qty or 0),
            filled_average_price=filled_average_price,
        )