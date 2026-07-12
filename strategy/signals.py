from __future__ import annotations

import pandas as pd

from config import settings
from utils.logger import setup_logger


logger = setup_logger("signals")


def generate_signals_for_symbol(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    Generate entry and exit signals for one stock.
    """

    required_columns = {
        "symbol",
        "timestamp",
        "close",
        "sma_short",
        "sma_long",
        "rsi",
        "atr",
        "momentum_score",
    }

    missing_columns = required_columns.difference(dataframe.columns)

    if missing_columns:
        raise ValueError(
            "Signal data is missing columns: "
            + ", ".join(sorted(missing_columns))
        )

    result = dataframe.copy()

    result = result.sort_values("timestamp").reset_index(drop=True)

    result["previous_rsi"] = result["rsi"].shift(1)

    # Broad momentum and trend conditions
    result["positive_trend"] = (
        result["sma_short"] > result["sma_long"]
    )

    result["price_above_long_sma"] = (
        result["close"] > result["sma_long"]
    )

    # RSI crosses from below 40 to at or above 40.
    result["rsi_entry_cross"] = (
        (result["previous_rsi"] < settings.rsi_entry_level)
        & (result["rsi"] >= settings.rsi_entry_level)
    )

    result["buy_signal"] = (
        result["positive_trend"]
        & result["price_above_long_sma"]
        & result["rsi_entry_cross"]
        & result["atr"].notna()
        & result["momentum_score"].notna()
    )

    # Exit conditions used once a position is open.
    result["rsi_overbought"] = (
        result["rsi"] > settings.rsi_exit_level
    )

    result["previous_rsi_overbought"] = (
        result["rsi_overbought"].shift(1).fillna(False)
    )

    result["rsi_exit_cross"] = (
        result["previous_rsi_overbought"]
        & (result["rsi"] <= settings.rsi_exit_level)
    )

    result["price_below_short_sma"] = (
        result["close"] < result["sma_short"]
    )

    result["trend_reversal"] = (
        result["sma_short"] < result["sma_long"]
    )

    result["technical_exit_signal"] = (
        result["rsi_exit_cross"]
        | result["price_below_short_sma"]
        | result["trend_reversal"]
    )

    return result


def generate_signals(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    Generate signals independently for each symbol.
    """

    if dataframe.empty:
        raise ValueError(
            "Cannot generate signals for an empty DataFrame."
        )

    groups: list[pd.DataFrame] = []

    for symbol, symbol_data in dataframe.groupby("symbol"):
        logger.info(
            "Generating signals for %s.",
            symbol,
        )

        signals = generate_signals_for_symbol(
            symbol_data
        )

        groups.append(signals)

    result = pd.concat(
        groups,
        ignore_index=True,
    )

    result = result.sort_values(
        ["timestamp", "symbol"]
    ).reset_index(drop=True)

    logger.info(
        "Generated %s buy signals.",
        int(result["buy_signal"].sum()),
    )

    return result


def rank_daily_signals(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    Rank buy signals by momentum score for each trading day.
    """

    result = dataframe.copy()

    result["signal_rank"] = pd.NA

    buy_rows = result["buy_signal"]

    result.loc[buy_rows, "signal_rank"] = (
        result.loc[buy_rows]
        .groupby("timestamp")["momentum_score"]
        .rank(
            method="first",
            ascending=False,
        )
        .astype("Int64")
    )

    return result
    