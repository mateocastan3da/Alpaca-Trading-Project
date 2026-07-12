from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import pandas as pd

from alpaca.data.enums import Adjustment, DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from config import DATA_DIRECTORY, settings
from utils.logger import setup_logger


logger = setup_logger("market_data")


class MarketDataService:
    """
    Retrieve, clean, save, and load historical stock data.
    """

    def __init__(self) -> None:
        """
        Initialize Alpaca's historical market-data client.
        """

        settings.validate_api_keys()

        self.client = StockHistoricalDataClient(
            api_key=settings.alpaca_api_key,
            secret_key=settings.alpaca_secret_key,
        )

        logger.info("Historical market-data client initialized.")

    def get_historical_bars(
        self,
        symbols: Iterable[str] | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        timeframe: TimeFrame = TimeFrame.Day,
    ) -> pd.DataFrame:
        """
        Retrieve historical OHLCV bars.

        Parameters
        ----------
        symbols:
            Ticker symbols to request. Uses the configured universe by default.
        start:
            Beginning of the historical period.
        end:
            End of the historical period.
        timeframe:
            Alpaca bar timeframe. Daily bars are used by default.

        Returns
        -------
        pd.DataFrame
            Cleaned historical bars with one row per symbol and timestamp.
        """

        symbol_list = list(symbols or settings.symbols)

        if not symbol_list:
            raise ValueError("At least one ticker symbol is required.")

        end_time = end or datetime.now(timezone.utc)

        start_time = start or (
            end_time - timedelta(
                days=settings.historical_lookback_days
            )
        )

        if start_time >= end_time:
            raise ValueError(
                "The historical start date must be before the end date."
            )

        logger.info(
            "Requesting %s bars for %s from %s through %s.",
            timeframe,
            ", ".join(symbol_list),
            start_time.date(),
            end_time.date(),
        )

        request = StockBarsRequest(
            symbol_or_symbols=symbol_list,
            timeframe=timeframe,
            start=start_time,
            end=end_time,
            adjustment=Adjustment.SPLIT,
            feed=DataFeed.IEX,
        )

        try:
            response = self.client.get_stock_bars(request)
            bars = response.df.reset_index()

        except Exception as error:
            logger.exception(
                "Alpaca historical-data request failed."
            )

            raise RuntimeError(
                "Could not retrieve historical market data from Alpaca."
            ) from error

        if bars.empty:
            logger.warning(
                "Alpaca returned no historical bars for the requested symbols."
            )
            return bars

        bars = self.clean_bars(bars)

        logger.info(
            "Retrieved %s bars covering %s symbols.",
            f"{len(bars):,}",
            bars["symbol"].nunique(),
        )

        return bars

    @staticmethod
    def clean_bars(
        dataframe: pd.DataFrame,
    ) -> pd.DataFrame:
        """
        Validate, clean, and sort historical OHLCV data.
        """

        cleaned = dataframe.copy()

        required_columns = {
            "symbol",
            "timestamp",
            "open",
            "high",
            "low",
            "close",
            "volume",
        }

        missing_columns = required_columns.difference(
            cleaned.columns
        )

        if missing_columns:
            missing_text = ", ".join(sorted(missing_columns))

            raise ValueError(
                f"Historical data is missing columns: {missing_text}"
            )

        cleaned["symbol"] = (
            cleaned["symbol"]
            .astype(str)
            .str.upper()
            .str.strip()
        )

        cleaned["timestamp"] = pd.to_datetime(
            cleaned["timestamp"],
            utc=True,
            errors="coerce",
        )

        numeric_columns = [
            "open",
            "high",
            "low",
            "close",
            "volume",
            "trade_count",
            "vwap",
        ]

        for column in numeric_columns:
            if column in cleaned.columns:
                cleaned[column] = pd.to_numeric(
                    cleaned[column],
                    errors="coerce",
                )

        cleaned = cleaned.dropna(
            subset=[
                "symbol",
                "timestamp",
                "open",
                "high",
                "low",
                "close",
                "volume",
            ]
        )

        cleaned = cleaned[
            (cleaned["open"] > 0)
            & (cleaned["high"] > 0)
            & (cleaned["low"] > 0)
            & (cleaned["close"] > 0)
            & (cleaned["volume"] >= 0)
        ]

        cleaned = cleaned.drop_duplicates(
            subset=["symbol", "timestamp"],
            keep="last",
        )

        cleaned = cleaned.sort_values(
            ["symbol", "timestamp"]
        ).reset_index(drop=True)

        return cleaned

    def save_bars(
        self,
        dataframe: pd.DataFrame,
        filename: str = "historical_bars.csv",
    ) -> Path:
        """
        Save historical bars as a CSV file.
        """

        if dataframe.empty:
            raise ValueError(
                "Cannot save historical data because the DataFrame is empty."
            )

        file_path = DATA_DIRECTORY / filename

        dataframe.to_csv(
            file_path,
            index=False,
        )

        logger.info(
            "Saved historical data to %s.",
            file_path,
        )

        return file_path

    def load_bars(
        self,
        filename: str = "historical_bars.csv",
    ) -> pd.DataFrame:
        """
        Load previously saved historical bars.
        """

        file_path = DATA_DIRECTORY / filename

        if not file_path.exists():
            raise FileNotFoundError(
                f"Historical-data file does not exist: {file_path}"
            )

        dataframe = pd.read_csv(
            file_path,
            parse_dates=["timestamp"],
        )

        dataframe = self.clean_bars(dataframe)

        logger.info(
            "Loaded %s historical bars from %s.",
            f"{len(dataframe):,}",
            file_path,
        )

        return dataframe