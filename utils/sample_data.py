from __future__ import annotations

import numpy as np
import pandas as pd

from config import settings


def create_sample_data(
    periods: int = 700,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Create synthetic daily OHLCV data for offline testing.

    This is only used when real Alpaca historical data is unavailable.
    """

    if periods < settings.momentum_long_period + 10:
        raise ValueError(
            "The sample must be long enough to calculate all indicators."
        )

    rng = np.random.default_rng(seed=seed)

    dates = pd.date_range(
        start="2023-01-02",
        periods=periods,
        freq="B",
        tz="UTC",
    )

    records: list[dict] = []

    for symbol_number, symbol in enumerate(settings.symbols):
        starting_price = 80 + symbol_number * 12

        daily_returns = rng.normal(
            loc=0.0005,
            scale=0.018,
            size=len(dates),
        )

        close_prices = (
            starting_price
            * np.cumprod(1 + daily_returns)
        )

        for index, timestamp in enumerate(dates):
            close = float(close_prices[index])

            open_price = close * (
                1 + rng.normal(0, 0.004)
            )

            high = max(
                open_price,
                close,
            ) * (
                1 + abs(rng.normal(0, 0.007))
            )

            low = min(
                open_price,
                close,
            ) * (
                1 - abs(rng.normal(0, 0.007))
            )

            volume = int(
                rng.integers(
                    500_000,
                    5_000_000,
                )
            )

            records.append(
                {
                    "symbol": symbol,
                    "timestamp": timestamp,
                    "open": open_price,
                    "high": high,
                    "low": low,
                    "close": close,
                    "volume": volume,
                }
            )

    return pd.DataFrame(records)