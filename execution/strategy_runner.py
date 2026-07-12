from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from config import DATA_DIRECTORY, settings
from data.live_quotes import LiveQuoteCollector
from data.market_data import MarketDataService
from execution.trading_service import TradingService
from strategy.indicators import add_indicators
from strategy.signals import generate_signals, rank_daily_signals
from utils.logger import setup_logger


logger = setup_logger("strategy_runner")


class PaperStrategyRunner:
    """
    Run one complete strategy cycle using real Alpaca data.

    The cycle:

    1. Loads historical bars.
    2. Recalculates indicators and signals.
    3. Retrieves current quotes.
    4. Retrieves paper-account positions and open orders.
    5. Evaluates buy and sell decisions.
    6. Optionally submits paper orders.
    7. Saves signals and decisions to CSV files.

    Orders are disabled by default.
    """

    def __init__(
        self,
        submit_orders: bool = False,
    ) -> None:
        settings.validate_strategy_settings()
        settings.validate_api_keys()

        self.submit_orders = submit_orders

        self.market_data = MarketDataService()
        self.quote_collector = LiveQuoteCollector()
        self.trading_service = TradingService()

        self.signal_output_path: Path = (
            DATA_DIRECTORY / "recent_signals.csv"
        )

        self.decision_output_path: Path = (
            DATA_DIRECTORY / "paper_cycle_decisions.csv"
        )

        logger.info(
            "Paper strategy runner initialized | Submit orders: %s",
            self.submit_orders,
        )

    def run_once(self) -> dict[str, Any]:
        """
        Execute one complete paper-strategy cycle.
        """

        cycle_timestamp = datetime.now(timezone.utc)

        logger.info(
            "Starting paper strategy cycle at %s.",
            cycle_timestamp.isoformat(),
        )

        historical_bars = self._load_historical_bars()

        indicator_data = add_indicators(
            historical_bars
        )

        signal_data = generate_signals(
            indicator_data
        )

        ranked_data = rank_daily_signals(
            signal_data
        )

        latest_signals = self._get_latest_signal_rows(
            ranked_data
        )

        current_quotes = (
            self.quote_collector.fetch_latest_quotes()
        )

        quote_map = self._create_quote_map(
            current_quotes
        )

        account_snapshot = (
            self.trading_service.system_snapshot()
        )

        current_positions = {
            str(position["symbol"]).upper(): position
            for position in account_snapshot["positions"]
        }

        open_order_symbols = {
            str(order["symbol"]).upper()
            for order in account_snapshot["open_orders"]
        }

        signal_records = self._build_signal_records(
            latest_signals=latest_signals,
            quote_map=quote_map,
            cycle_timestamp=cycle_timestamp,
        )

        decisions: list[dict[str, Any]] = []

        for row in latest_signals.itertuples(
            index=False
        ):
            symbol = str(row.symbol).upper()

            has_position = (
                symbol in current_positions
            )

            has_open_order = (
                symbol in open_order_symbols
            )

            buy_signal = bool(row.buy_signal)

            technical_exit = bool(
                row.technical_exit_signal
            )

            if technical_exit and has_position:
                decision = self._evaluate_exit(
                    symbol=symbol,
                    cycle_timestamp=cycle_timestamp,
                )

                decisions.append(decision)

                # Do not also evaluate a buy for the same asset.
                continue

            if buy_signal:
                decision = self._evaluate_entry(
                    symbol=symbol,
                    signal_row=row,
                    quote_map=quote_map,
                    has_position=has_position,
                    has_open_order=has_open_order,
                    cycle_timestamp=cycle_timestamp,
                )

                decisions.append(decision)

            else:
                decisions.append(
                    {
                        "cycle_timestamp": cycle_timestamp,
                        "symbol": symbol,
                        "action": "hold",
                        "approved": False,
                        "submitted": False,
                        "quantity": 0,
                        "estimated_entry_price": None,
                        "atr": self._safe_float(row.atr),
                        "reason": "No new buy or exit action.",
                        "order_id": None,
                        "order_status": None,
                    }
                )

        signals_dataframe = pd.DataFrame(
            signal_records
        )

        decisions_dataframe = pd.DataFrame(
            decisions
        )

        self._save_cycle_results(
            signals_dataframe=signals_dataframe,
            decisions_dataframe=decisions_dataframe,
        )

        summary = {
            "cycle_timestamp": cycle_timestamp,
            "submit_orders": self.submit_orders,
            "account": account_snapshot["account"],
            "positions": account_snapshot["positions"],
            "open_orders": account_snapshot["open_orders"],
            "latest_signals": signals_dataframe,
            "decisions": decisions_dataframe,
        }

        logger.info(
            (
                "Paper strategy cycle completed | "
                "Signals: %s | Decisions: %s | "
                "Orders enabled: %s"
            ),
            len(signals_dataframe),
            len(decisions_dataframe),
            self.submit_orders,
        )

        return summary

    def _load_historical_bars(
        self,
    ) -> pd.DataFrame:
        """
        Load the stored real Alpaca historical bars.
        """

        historical_path = (
            DATA_DIRECTORY / "historical_bars.csv"
        )

        if not historical_path.exists():
            raise FileNotFoundError(
                "stored_data/historical_bars.csv was not found. "
                "Run the historical-data downloader first."
            )

        bars = self.market_data.load_bars(
            filename="historical_bars.csv"
        )

        if bars.empty:
            raise ValueError(
                "The stored historical-bar file is empty."
            )

        return bars

    @staticmethod
    def _get_latest_signal_rows(
        dataframe: pd.DataFrame,
    ) -> pd.DataFrame:
        """
        Return the most recent signal row for every symbol.
        """

        latest_rows = (
            dataframe
            .sort_values(["symbol", "timestamp"])
            .groupby("symbol", as_index=False)
            .tail(1)
            .sort_values("symbol")
            .reset_index(drop=True)
        )

        return latest_rows

    @staticmethod
    def _create_quote_map(
        quotes: pd.DataFrame,
    ) -> dict[str, dict[str, Any]]:
        """
        Convert the quote DataFrame into a dictionary by ticker.
        """

        if quotes.empty:
            return {}

        return {
            str(row.symbol).upper(): {
                "bid_price": float(row.bid_price),
                "ask_price": float(row.ask_price),
                "mid_price": (
                    float(row.mid_price)
                    if pd.notna(row.mid_price)
                    else None
                ),
                "spread": (
                    float(row.spread)
                    if pd.notna(row.spread)
                    else None
                ),
                "quote_timestamp": row.quote_timestamp,
            }
            for row in quotes.itertuples(
                index=False
            )
        }

    def _build_signal_records(
        self,
        latest_signals: pd.DataFrame,
        quote_map: dict[str, dict[str, Any]],
        cycle_timestamp: datetime,
    ) -> list[dict[str, Any]]:
        """
        Convert the latest strategy rows into clean signal records.
        """

        records: list[dict[str, Any]] = []

        for row in latest_signals.itertuples(
            index=False
        ):
            symbol = str(row.symbol).upper()

            quote = quote_map.get(
                symbol,
                {},
            )

            signal_rank = (
                int(row.signal_rank)
                if pd.notna(row.signal_rank)
                else None
            )

            records.append(
                {
                    "cycle_timestamp": cycle_timestamp,
                    "bar_timestamp": row.timestamp,
                    "symbol": symbol,
                    "close": self._safe_float(row.close),
                    "bid_price": quote.get("bid_price"),
                    "ask_price": quote.get("ask_price"),
                    "mid_price": quote.get("mid_price"),
                    "spread": quote.get("spread"),
                    "sma_short": self._safe_float(
                        row.sma_short
                    ),
                    "sma_long": self._safe_float(
                        row.sma_long
                    ),
                    "rsi": self._safe_float(row.rsi),
                    "atr": self._safe_float(row.atr),
                    "momentum_score": self._safe_float(
                        row.momentum_score
                    ),
                    "buy_signal": bool(
                        row.buy_signal
                    ),
                    "technical_exit_signal": bool(
                        row.technical_exit_signal
                    ),
                    "signal_rank": signal_rank,
                }
            )

        return records

    def _evaluate_entry(
        self,
        symbol: str,
        signal_row: Any,
        quote_map: dict[str, dict[str, Any]],
        has_position: bool,
        has_open_order: bool,
        cycle_timestamp: datetime,
    ) -> dict[str, Any]:
        """
        Evaluate one buy signal.
        """

        if has_position:
            return {
                "cycle_timestamp": cycle_timestamp,
                "symbol": symbol,
                "action": "buy",
                "approved": False,
                "submitted": False,
                "quantity": 0,
                "estimated_entry_price": None,
                "atr": self._safe_float(signal_row.atr),
                "reason": "A position in this symbol is already open.",
                "order_id": None,
                "order_status": None,
            }

        if has_open_order:
            return {
                "cycle_timestamp": cycle_timestamp,
                "symbol": symbol,
                "action": "buy",
                "approved": False,
                "submitted": False,
                "quantity": 0,
                "estimated_entry_price": None,
                "atr": self._safe_float(signal_row.atr),
                "reason": "An open order already exists for this symbol.",
                "order_id": None,
                "order_status": None,
            }

        quote = quote_map.get(
            symbol,
            {},
        )

        ask_price = quote.get(
            "ask_price"
        )

        mid_price = quote.get(
            "mid_price"
        )

        close_price = self._safe_float(
            signal_row.close
        )

        estimated_entry_price = (
            ask_price
            if ask_price is not None
            and ask_price > 0
            else mid_price
            if mid_price is not None
            and mid_price > 0
            else close_price
        )

        atr = self._safe_float(
            signal_row.atr
        )

        if (
            estimated_entry_price is None
            or estimated_entry_price <= 0
        ):
            return {
                "cycle_timestamp": cycle_timestamp,
                "symbol": symbol,
                "action": "buy",
                "approved": False,
                "submitted": False,
                "quantity": 0,
                "estimated_entry_price": estimated_entry_price,
                "atr": atr,
                "reason": "No valid current price was available.",
                "order_id": None,
                "order_status": None,
            }

        if atr is None or atr <= 0:
            return {
                "cycle_timestamp": cycle_timestamp,
                "symbol": symbol,
                "action": "buy",
                "approved": False,
                "submitted": False,
                "quantity": 0,
                "estimated_entry_price": estimated_entry_price,
                "atr": atr,
                "reason": "No valid ATR was available.",
                "order_id": None,
                "order_status": None,
            }

        try:
            trade_decision = (
                self.trading_service.evaluate_buy(
                    symbol=symbol,
                    entry_price=estimated_entry_price,
                    atr=atr,
                    submit_order=self.submit_orders,
                )
            )

        except Exception as error:
            logger.exception(
                "Buy evaluation failed for %s.",
                symbol,
            )

            return {
                "cycle_timestamp": cycle_timestamp,
                "symbol": symbol,
                "action": "buy",
                "approved": False,
                "submitted": False,
                "quantity": 0,
                "estimated_entry_price": estimated_entry_price,
                "atr": atr,
                "reason": f"Buy evaluation error: {error}",
                "order_id": None,
                "order_status": None,
            }

        sizing = trade_decision.sizing
        order = trade_decision.order

        quantity = (
            sizing.final_quantity
            if sizing is not None
            else 0
        )

        return {
            "cycle_timestamp": cycle_timestamp,
            "symbol": symbol,
            "action": "buy",
            "approved": trade_decision.approved,
            "submitted": order is not None,
            "quantity": quantity,
            "estimated_entry_price": estimated_entry_price,
            "atr": atr,
            "reason": trade_decision.reason,
            "order_id": (
                order.order_id
                if order is not None
                else None
            ),
            "order_status": (
                order.status
                if order is not None
                else None
            ),
        }

    def _evaluate_exit(
        self,
        symbol: str,
        cycle_timestamp: datetime,
    ) -> dict[str, Any]:
        """
        Evaluate closing an existing position.
        """

        try:
            trade_decision = (
                self.trading_service.close_position(
                    symbol=symbol,
                    submit_order=self.submit_orders,
                )
            )

        except Exception as error:
            logger.exception(
                "Sell evaluation failed for %s.",
                symbol,
            )

            return {
                "cycle_timestamp": cycle_timestamp,
                "symbol": symbol,
                "action": "sell",
                "approved": False,
                "submitted": False,
                "quantity": 0,
                "estimated_entry_price": None,
                "atr": None,
                "reason": f"Sell evaluation error: {error}",
                "order_id": None,
                "order_status": None,
            }

        order = trade_decision.order

        return {
            "cycle_timestamp": cycle_timestamp,
            "symbol": symbol,
            "action": "sell",
            "approved": trade_decision.approved,
            "submitted": order is not None,
            "quantity": (
                int(order.quantity)
                if order is not None
                else 0
            ),
            "estimated_entry_price": None,
            "atr": None,
            "reason": trade_decision.reason,
            "order_id": (
                order.order_id
                if order is not None
                else None
            ),
            "order_status": (
                order.status
                if order is not None
                else None
            ),
        }

    def _save_cycle_results(
        self,
        signals_dataframe: pd.DataFrame,
        decisions_dataframe: pd.DataFrame,
    ) -> None:
        """
        Append cycle outputs to CSV files.
        """

        if not signals_dataframe.empty:
            signals_file_exists = (
                self.signal_output_path.exists()
            )

            signals_dataframe.to_csv(
                self.signal_output_path,
                mode="a",
                header=not signals_file_exists,
                index=False,
            )

            logger.info(
                "Saved %s signal rows to %s.",
                len(signals_dataframe),
                self.signal_output_path,
            )

        if not decisions_dataframe.empty:
            decisions_file_exists = (
                self.decision_output_path.exists()
            )

            decisions_dataframe.to_csv(
                self.decision_output_path,
                mode="a",
                header=not decisions_file_exists,
                index=False,
            )

            logger.info(
                "Saved %s decision rows to %s.",
                len(decisions_dataframe),
                self.decision_output_path,
            )

    @staticmethod
    def _safe_float(
        value: Any,
    ) -> float | None:
        """
        Safely convert a value to float.
        """

        if value is None or pd.isna(value):
            return None

        return float(value)