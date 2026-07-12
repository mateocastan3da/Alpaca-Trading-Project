from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


# Load variables from the .env file.
load_dotenv()


BASE_DIRECTORY = Path(__file__).resolve().parent
DATA_DIRECTORY = BASE_DIRECTORY / "stored_data"
LOG_DIRECTORY = BASE_DIRECTORY / "logs"

DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)
LOG_DIRECTORY.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Settings:
    """
    Central settings for the trading system.
    """

    # Alpaca credentials
    alpaca_api_key: str = field(
        default_factory=lambda: os.getenv("ALPACA_API_KEY", "")
    )

    alpaca_secret_key: str = field(
        default_factory=lambda: os.getenv("ALPACA_SECRET_KEY", "")
    )

    # Trading universe
    symbols: tuple[str, ...] = (
        "AVGO",
        "MU",
        "PLTR",
        "ORCL",
        "LMT",
        "NOC",
        "RTX",
        "GD",
        "XOM",
        "WMT",
    )

    # Strategy parameters
    rsi_period: int = 14
    rsi_entry_level: float = 40.0
    rsi_exit_level: float = 70.0

    short_sma_period: int = 20
    long_sma_period: int = 50
    atr_period: int = 14

    momentum_short_period: int = 20
    momentum_long_period: int = 60
    volatility_period: int = 20

    # Risk parameters
    risk_per_trade: float = 0.01
    max_position_pct: float = 0.10

    stop_atr_multiple: float = 2.0
    target_atr_multiple: float = 3.0

    max_open_positions: int = 6
    max_positions_per_sector: int = 2
    max_sector_exposure: float = 0.20

    # Exit parameters
    max_holding_days: int = 20

    # Backtest parameters
    initial_capital: float = 100_000.0
    historical_lookback_days: int = 1_095
    estimated_slippage_pct: float = 0.001

    # Trading mode
    paper_trading: bool = True

    def validate_strategy_settings(self) -> None:
        """
        Validate strategy and risk settings without requiring API keys.
        """

        if self.short_sma_period >= self.long_sma_period:
            raise ValueError(
                "short_sma_period must be smaller than long_sma_period."
            )

        if not 0 < self.risk_per_trade <= 0.05:
            raise ValueError(
                "risk_per_trade must be above 0 and no more than 5%."
            )

        if not 0 < self.max_position_pct <= 1:
            raise ValueError(
                "max_position_pct must be between 0 and 1."
            )

        if self.stop_atr_multiple <= 0:
            raise ValueError(
                "stop_atr_multiple must be greater than 0."
            )

        if self.target_atr_multiple <= 0:
            raise ValueError(
                "target_atr_multiple must be greater than 0."
            )

        if self.max_open_positions < 1:
            raise ValueError(
                "max_open_positions must be at least 1."
            )

    def validate_api_keys(self) -> None:
        """
        Validate Alpaca credentials before making an API request.
        """

        if not self.alpaca_api_key:
            raise ValueError(
                "ALPACA_API_KEY is missing from the .env file."
            )

        if not self.alpaca_secret_key:
            raise ValueError(
                "ALPACA_SECRET_KEY is missing from the .env file."
            )


settings = Settings()
