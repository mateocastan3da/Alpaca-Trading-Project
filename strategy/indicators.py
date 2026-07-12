from __future__ import annotations

import numpy as np
import pandas as pd

from config import settings
from utils.logger import setup_logger


logger = setup_logger("indicators")


def calculate_rsi(
    close: pd.Series,
    period: int = settings.rsi_period,
) -> pd.Series:
    """
    Calculate the Relative Strength Index using Wilder's smoothing.
    """

    if period <= 0:
        raise ValueError("RSI period must be greater than zero.")

    price_change = close.diff()

    gains = price_change.clip(lower=0)
    losses = -price_change.clip(upper=0)

    average_gain = gains.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()

    relative_strength = average_gain / average_loss.replace(0, np.nan)

    rsi = 100 - (100 / (1 + relative_strength))

    # If there were gains but no losses, RSI should be 100.
    rsi = rsi.where(average_loss != 0, 100)

    # If there were neither gains nor losses, RSI is neutral.
    flat_market = (average_gain == 0) & (average_loss == 0)
    rsi = rsi.where(~flat_market, 50)

    return rsi


def calculate_atr(
    dataframe: pd.DataFrame,
    period: int = settings.atr_period,
) -> pd.Series:
    """
    Calculate Average True Range using Wilder's smoothing.
    """

    if period <= 0:
        raise ValueError("ATR period must be greater than zero.")

    required_columns = {"high", "low", "close"}

    missing_columns = required_columns.difference(dataframe.columns)

    if missing_columns:
        raise ValueError(
            "ATR calculation is missing columns: "
            + ", ".join(sorted(missing_columns))
        )

    previous_close = dataframe["close"].shift(1)

    high_low = dataframe["high"] - dataframe["low"]
    high_previous_close = (
        dataframe["high"] - previous_close
    ).abs()
    low_previous_close = (
        dataframe["low"] - previous_close
    ).abs()

    true_range = pd.concat(
        [
            high_low,
            high_previous_close,
            low_previous_close,
        ],
        axis=1,
    ).max(axis=1)

    atr = true_range.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()

    return atr


def calculate_indicators_for_symbol(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    Calculate all indicators for one stock.
    """

    required_columns = {
        "symbol",
        "timestamp",
        "open",
        "high",
        "low",
        "close",
        "volume",
    }

    missing_columns = required_columns.difference(dataframe.columns)

    if missing_columns:
        raise ValueError(
            "Indicator data is missing columns: "
            + ", ".join(sorted(missing_columns))
        )

    result = dataframe.copy()

    result = result.sort_values("timestamp").reset_index(drop=True)

    result["sma_short"] = result["close"].rolling(
        settings.short_sma_period
    ).mean()

    result["sma_long"] = result["close"].rolling(
        settings.long_sma_period
    ).mean()

    result["rsi"] = calculate_rsi(
        result["close"],
        settings.rsi_period,
    )

    result["atr"] = calculate_atr(
        result,
        settings.atr_period,
    )

    result["return_20d"] = result["close"].pct_change(
        settings.momentum_short_period
    )

    result["return_60d"] = result["close"].pct_change(
        settings.momentum_long_period
    )

    daily_returns = result["close"].pct_change()

    result["volatility_20d"] = (
        daily_returns
        .rolling(settings.volatility_period)
        .std()
        * np.sqrt(252)
    )

    result["momentum_score"] = (
        0.50 * result["return_20d"]
        + 0.30 * result["return_60d"]
        - 0.20 * result["volatility_20d"]
    )

    return result


def add_indicators(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    Calculate indicators independently for every symbol.
    """

    if dataframe.empty:
        raise ValueError(
            "Cannot calculate indicators for an empty DataFrame."
        )

    if "symbol" not in dataframe.columns:
        raise ValueError(
            "The DataFrame must contain a symbol column."
        )

    groups: list[pd.DataFrame] = []

    for symbol, symbol_data in dataframe.groupby("symbol"):
        logger.info(
            "Calculating indicators for %s.",
            symbol,
        )

        calculated = calculate_indicators_for_symbol(
            symbol_data
        )

        groups.append(calculated)

    result = pd.concat(
        groups,
        ignore_index=True,
    )

    result = result.sort_values(
        ["symbol", "timestamp"]
    ).reset_index(drop=True)

    logger.info(
        "Indicators calculated for %s symbols.",
        result["symbol"].nunique(),
    )

    return result
    