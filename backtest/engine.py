from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from config import settings
from risk.position_sizing import calculate_position_size
from risk.risk_manager import check_new_position
from utils.logger import setup_logger


logger = setup_logger("backtest_engine")


@dataclass
class OpenPosition:
    """
    Represents one position currently held by the backtest.
    """

    symbol: str
    quantity: int
    entry_date: pd.Timestamp
    entry_price: float
    stop_price: float
    target_price: float
    entry_atr: float
    days_held: int = 0


@dataclass
class CompletedTrade:
    """
    Stores the result of one completed trade.
    """

    symbol: str
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_price: float
    exit_price: float
    quantity: int
    exit_reason: str
    days_held: int
    pnl: float
    return_pct: float


@dataclass
class BacktestResult:
    """
    Stores all outputs produced by the backtest.
    """

    initial_capital: float
    final_equity: float
    final_cash: float
    trades: pd.DataFrame
    equity_curve: pd.DataFrame
    open_positions: dict[str, OpenPosition]


class BacktestEngine:
    """
    Long-only daily backtesting engine.

    Signals are generated using the closing information from one trading day.
    Entry and technical-exit orders are executed at the next day's open.
    """

    def __init__(
        self,
        initial_capital: float = settings.initial_capital,
    ) -> None:
        if initial_capital <= 0:
            raise ValueError(
                "Initial capital must be greater than zero."
            )

        self.initial_capital = float(initial_capital)
        self.cash = float(initial_capital)

        self.positions: dict[str, OpenPosition] = {}
        self.completed_trades: list[CompletedTrade] = []
        self.equity_records: list[dict[str, Any]] = []

        # Orders created from yesterday's closing signals.
        self.pending_entries: list[dict[str, Any]] = []
        self.pending_exits: set[str] = set()

    def run(
        self,
        dataframe: pd.DataFrame,
    ) -> BacktestResult:
        """
        Run the backtest across a DataFrame containing indicators and signals.
        """

        self._validate_input(dataframe)

        data = dataframe.copy()

        data["timestamp"] = pd.to_datetime(
            data["timestamp"],
            utc=True,
        )

        data = data.sort_values(
            ["timestamp", "symbol"]
        ).reset_index(drop=True)

        trading_dates = (
            data["timestamp"]
            .drop_duplicates()
            .sort_values()
            .tolist()
        )

        logger.info(
            "Starting backtest with $%.2f across %s trading days.",
            self.initial_capital,
            len(trading_dates),
        )

        for current_date in trading_dates:
            daily_data = data[
                data["timestamp"] == current_date
            ].copy()

            daily_data = daily_data.set_index(
                "symbol",
                drop=False,
            )

            # Orders generated yesterday execute at today's open.
            self._execute_pending_exits(
                current_date=current_date,
                daily_data=daily_data,
            )

            self._execute_pending_entries(
                current_date=current_date,
                daily_data=daily_data,
            )

            # Stops and targets may trigger during today's trading session.
            self._process_intraday_exits(
                current_date=current_date,
                daily_data=daily_data,
            )

            self._increment_holding_periods()

            # Record closing account equity.
            closing_equity = self._calculate_equity(
                daily_data=daily_data,
            )

            self.equity_records.append(
                {
                    "timestamp": current_date,
                    "cash": self.cash,
                    "market_value": closing_equity - self.cash,
                    "equity": closing_equity,
                    "open_positions": len(self.positions),
                }
            )

            # Today's close generates orders for tomorrow.
            self._create_pending_exits(
                daily_data=daily_data,
            )

            self._create_pending_entries(
                daily_data=daily_data,
            )

        final_equity = self._finalize_open_positions(
            dataframe=data,
        )

        trades_dataframe = pd.DataFrame(
            [
                trade.__dict__
                for trade in self.completed_trades
            ]
        )

        equity_curve = pd.DataFrame(
            self.equity_records
        )

        logger.info(
            (
                "Backtest complete | "
                "Final equity: $%.2f | "
                "Completed trades: %s"
            ),
            final_equity,
            len(self.completed_trades),
        )

        return BacktestResult(
            initial_capital=self.initial_capital,
            final_equity=final_equity,
            final_cash=self.cash,
            trades=trades_dataframe,
            equity_curve=equity_curve,
            open_positions=self.positions.copy(),
        )

    def _execute_pending_entries(
        self,
        current_date: pd.Timestamp,
        daily_data: pd.DataFrame,
    ) -> None:
        """
        Execute yesterday's entry signals at today's opening price.
        """

        if not self.pending_entries:
            return

        pending = sorted(
            self.pending_entries,
            key=lambda item: item["signal_rank"],
        )

        self.pending_entries = []

        for order in pending:
            symbol = order["symbol"]

            if symbol not in daily_data.index:
                continue

            if symbol in self.positions:
                continue

            if len(self.positions) >= settings.max_open_positions:
                break

            bar = daily_data.loc[symbol]

            entry_price = float(bar["open"])
            atr = float(order["atr"])

            current_equity = self._calculate_equity(
                daily_data=daily_data,
            )

            try:
                sizing = calculate_position_size(
                    symbol=symbol,
                    account_equity=current_equity,
                    entry_price=entry_price,
                    atr=atr,
                )

            except ValueError as error:
                logger.warning(
                    "Position sizing rejected %s: %s",
                    symbol,
                    error,
                )
                continue

            # Cannot spend more cash than the account currently holds.
            affordable_quantity = int(
                self.cash // entry_price
            )

            final_quantity = min(
                sizing.final_quantity,
                affordable_quantity,
            )

            if final_quantity < 1:
                continue

            proposed_position_value = (
                final_quantity * entry_price
            )

            open_position_values = {
                open_symbol: (
                    position.quantity
                    * float(
                        daily_data.loc[open_symbol, "close"]
                        if open_symbol in daily_data.index
                        else position.entry_price
                    )
                )
                for open_symbol, position in self.positions.items()
            }

            risk_check = check_new_position(
                symbol=symbol,
                account_equity=current_equity,
                proposed_position_value=proposed_position_value,
                open_positions=open_position_values,
            )

            if not risk_check.approved:
                logger.info(
                    "Entry rejected for %s: %s",
                    symbol,
                    risk_check.reason,
                )
                continue

            slippage_multiplier = (
                1 + settings.estimated_slippage_pct
            )

            executed_price = (
                entry_price * slippage_multiplier
            )

            position_cost = (
                final_quantity * executed_price
            )

            if position_cost > self.cash:
                continue

            stop_price = max(
                0.01,
                executed_price
                - atr * settings.stop_atr_multiple,
            )

            target_price = (
                executed_price
                + atr * settings.target_atr_multiple
            )

            self.cash -= position_cost

            self.positions[symbol] = OpenPosition(
                symbol=symbol,
                quantity=final_quantity,
                entry_date=current_date,
                entry_price=executed_price,
                stop_price=stop_price,
                target_price=target_price,
                entry_atr=atr,
                days_held=0,
            )

            logger.info(
                (
                    "BUY %s | Date: %s | Quantity: %s | "
                    "Price: $%.2f | Stop: $%.2f | Target: $%.2f"
                ),
                symbol,
                current_date.date(),
                final_quantity,
                executed_price,
                stop_price,
                target_price,
            )

    def _execute_pending_exits(
        self,
        current_date: pd.Timestamp,
        daily_data: pd.DataFrame,
    ) -> None:
        """
        Execute technical and time exits at today's opening price.
        """

        symbols_to_exit = list(self.pending_exits)
        self.pending_exits.clear()

        for symbol in symbols_to_exit:
            if symbol not in self.positions:
                continue

            if symbol not in daily_data.index:
                continue

            opening_price = float(
                daily_data.loc[symbol, "open"]
            )

            self._close_position(
                symbol=symbol,
                exit_date=current_date,
                exit_price=opening_price,
                exit_reason="technical_or_time_exit",
            )

    def _process_intraday_exits(
        self,
        current_date: pd.Timestamp,
        daily_data: pd.DataFrame,
    ) -> None:
        """
        Process ATR stop-loss and profit-target exits.

        If both the stop and target are touched during the same bar,
        the stop is assumed to occur first. This is conservative.
        """

        symbols = list(self.positions.keys())

        for symbol in symbols:
            if symbol not in daily_data.index:
                continue

            position = self.positions[symbol]
            bar = daily_data.loc[symbol]

            daily_low = float(bar["low"])
            daily_high = float(bar["high"])

            stop_hit = (
                daily_low <= position.stop_price
            )

            target_hit = (
                daily_high >= position.target_price
            )

            if stop_hit:
                self._close_position(
                    symbol=symbol,
                    exit_date=current_date,
                    exit_price=position.stop_price,
                    exit_reason="stop_loss",
                )

            elif target_hit:
                self._close_position(
                    symbol=symbol,
                    exit_date=current_date,
                    exit_price=position.target_price,
                    exit_reason="profit_target",
                )

    def _create_pending_entries(
        self,
        daily_data: pd.DataFrame,
    ) -> None:
        """
        Store closing buy signals for execution at the next day's open.
        """

        candidates = daily_data[
            daily_data["buy_signal"]
        ].copy()

        if candidates.empty:
            self.pending_entries = []
            return

        candidates = candidates.sort_values(
            "signal_rank",
            na_position="last",
        )

        new_orders: list[dict[str, Any]] = []

        for _, row in candidates.iterrows():
            symbol = str(row["symbol"])

            if symbol in self.positions:
                continue

            if pd.isna(row["atr"]):
                continue

            signal_rank = (
                int(row["signal_rank"])
                if pd.notna(row["signal_rank"])
                else 999
            )

            new_orders.append(
                {
                    "symbol": symbol,
                    "atr": float(row["atr"]),
                    "signal_rank": signal_rank,
                }
            )

        self.pending_entries = new_orders

    def _create_pending_exits(
        self,
        daily_data: pd.DataFrame,
    ) -> None:
        """
        Store closing technical or maximum-holding-period exit signals.
        """

        for symbol, position in self.positions.items():
            technical_exit = False

            if symbol in daily_data.index:
                technical_exit = bool(
                    daily_data.loc[
                        symbol,
                        "technical_exit_signal",
                    ]
                )

            time_exit = (
                position.days_held
                >= settings.max_holding_days
            )

            if technical_exit or time_exit:
                self.pending_exits.add(symbol)

    def _increment_holding_periods(self) -> None:
        """
        Increase the holding period of every open position.
        """

        for position in self.positions.values():
            position.days_held += 1

    def _calculate_equity(
        self,
        daily_data: pd.DataFrame,
    ) -> float:
        """
        Calculate marked-to-market account equity.
        """

        market_value = 0.0

        for symbol, position in self.positions.items():
            if symbol in daily_data.index:
                market_price = float(
                    daily_data.loc[symbol, "close"]
                )
            else:
                market_price = position.entry_price

            market_value += (
                position.quantity * market_price
            )

        return self.cash + market_value

    def _close_position(
        self,
        symbol: str,
        exit_date: pd.Timestamp,
        exit_price: float,
        exit_reason: str,
    ) -> None:
        """
        Close a position and store the completed trade.
        """

        position = self.positions.pop(symbol)

        slippage_multiplier = (
            1 - settings.estimated_slippage_pct
        )

        executed_exit_price = (
            exit_price * slippage_multiplier
        )

        proceeds = (
            position.quantity * executed_exit_price
        )

        self.cash += proceeds

        pnl = (
            executed_exit_price
            - position.entry_price
        ) * position.quantity

        return_pct = (
            executed_exit_price
            / position.entry_price
            - 1
        )

        trade = CompletedTrade(
            symbol=symbol,
            entry_date=position.entry_date,
            exit_date=exit_date,
            entry_price=position.entry_price,
            exit_price=executed_exit_price,
            quantity=position.quantity,
            exit_reason=exit_reason,
            days_held=position.days_held,
            pnl=pnl,
            return_pct=return_pct,
        )

        self.completed_trades.append(trade)

        logger.info(
            (
                "SELL %s | Date: %s | Quantity: %s | "
                "Price: $%.2f | P&L: $%.2f | Reason: %s"
            ),
            symbol,
            exit_date.date(),
            position.quantity,
            executed_exit_price,
            pnl,
            exit_reason,
        )

    def _finalize_open_positions(
        self,
        dataframe: pd.DataFrame,
    ) -> float:
        """
        Close any remaining positions using the last available closing price.
        """

        if dataframe.empty:
            return self.cash

        final_date = dataframe["timestamp"].max()

        final_rows = (
            dataframe[
                dataframe["timestamp"] == final_date
            ]
            .set_index("symbol")
        )

        for symbol in list(self.positions.keys()):
            if symbol not in final_rows.index:
                continue

            final_close = float(
                final_rows.loc[symbol, "close"]
            )

            self._close_position(
                symbol=symbol,
                exit_date=final_date,
                exit_price=final_close,
                exit_reason="end_of_backtest",
            )

        # Update the last equity record after liquidating positions.
        final_equity = self.cash

        if self.equity_records:
            self.equity_records[-1]["cash"] = self.cash
            self.equity_records[-1]["market_value"] = 0.0
            self.equity_records[-1]["equity"] = final_equity
            self.equity_records[-1]["open_positions"] = 0

        return final_equity

    @staticmethod
    def _validate_input(
        dataframe: pd.DataFrame,
    ) -> None:
        """
        Validate columns required by the backtesting engine.
        """

        required_columns = {
            "symbol",
            "timestamp",
            "open",
            "high",
            "low",
            "close",
            "atr",
            "buy_signal",
            "technical_exit_signal",
            "signal_rank",
        }

        missing_columns = required_columns.difference(
            dataframe.columns
        )

        if missing_columns:
            raise ValueError(
                "Backtest data is missing columns: "
                + ", ".join(sorted(missing_columns))
            )

        if dataframe.empty:
            raise ValueError(
                "Backtest DataFrame cannot be empty."
            )