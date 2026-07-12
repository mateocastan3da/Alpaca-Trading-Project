from __future__ import annotations

import numpy as np
import pandas as pd


def calculate_performance_metrics(
    initial_capital: float,
    final_equity: float,
    trades: pd.DataFrame,
    equity_curve: pd.DataFrame,
) -> dict[str, float | int]:
    """
    Calculate basic portfolio and trade-performance metrics.
    """

    total_return = (
        final_equity / initial_capital - 1
    )

    if equity_curve.empty:
        maximum_drawdown = 0.0
    else:
        equity = equity_curve["equity"].astype(float)

        rolling_peak = equity.cummax()

        drawdown = (
            equity / rolling_peak - 1
        )

        maximum_drawdown = float(
            drawdown.min()
        )

    number_of_trades = len(trades)

    if trades.empty:
        winning_trades = 0
        losing_trades = 0
        hit_rate = 0.0
        average_trade_pnl = 0.0
        average_win = 0.0
        average_loss = 0.0
        profit_factor = 0.0

    else:
        winning = trades[
            trades["pnl"] > 0
        ]

        losing = trades[
            trades["pnl"] < 0
        ]

        winning_trades = len(winning)
        losing_trades = len(losing)

        hit_rate = (
            winning_trades / number_of_trades
            if number_of_trades > 0
            else 0.0
        )

        average_trade_pnl = float(
            trades["pnl"].mean()
        )

        average_win = (
            float(winning["pnl"].mean())
            if not winning.empty
            else 0.0
        )

        average_loss = (
            float(losing["pnl"].mean())
            if not losing.empty
            else 0.0
        )

        gross_profit = float(
            winning["pnl"].sum()
        )

        gross_loss = abs(
            float(losing["pnl"].sum())
        )

        profit_factor = (
            gross_profit / gross_loss
            if gross_loss > 0
            else np.inf if gross_profit > 0 else 0.0
        )

    return {
        "initial_capital": initial_capital,
        "final_equity": final_equity,
        "total_return": total_return,
        "maximum_drawdown": maximum_drawdown,
        "number_of_trades": number_of_trades,
        "winning_trades": winning_trades,
        "losing_trades": losing_trades,
        "hit_rate": hit_rate,
        "average_trade_pnl": average_trade_pnl,
        "average_win": average_win,
        "average_loss": average_loss,
        "profit_factor": profit_factor,
    }