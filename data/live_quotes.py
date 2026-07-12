from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import pandas as pd

from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockLatestQuoteRequest

from config import DATA_DIRECTORY, settings
from utils.logger import setup_logger


logger = setup_logger("live_quotes")


class LiveQuoteCollector:
    """
    Poll and store the latest Alpaca bid/ask quotes.

    This collector only retrieves market data. It does not submit orders.
    """

    def __init__(
        self,
        output_filename: str = "live_quotes.csv",
    ) -> None:
        settings.validate_api_keys()

        self.client = StockHistoricalDataClient(
            api_key=settings.alpaca_api_key,
            secret_key=settings.alpaca_secret_key,
        )

        self.output_path: Path = (
            DATA_DIRECTORY / output_filename
        )

        logger.info(
            "Live quote collector initialized."
        )

    def fetch_latest_quotes(
        self,
        symbols: Iterable[str] | None = None,
    ) -> pd.DataFrame:
        """
        Retrieve the most recent bid and ask for each requested symbol.
        """

        symbol_list = [
            str(symbol).upper().strip()
            for symbol in (
                symbols
                if symbols is not None
                else settings.symbols
            )
        ]

        if not symbol_list:
            raise ValueError(
                "At least one ticker symbol is required."
            )

        request = StockLatestQuoteRequest(
            symbol_or_symbols=symbol_list,
            feed=DataFeed.IEX,
        )

        try:
            quote_response = (
                self.client.get_stock_latest_quote(
                    request
                )
            )

        except Exception as error:
            logger.exception(
                "Latest-quote request failed."
            )

            raise RuntimeError(
                "Could not retrieve latest quotes from Alpaca."
            ) from error

        collection_time = datetime.now(
            timezone.utc
        )

        records: list[dict] = []

        for symbol in symbol_list:
            quote = quote_response.get(symbol)

            if quote is None:
                logger.warning(
                    "No quote was returned for %s.",
                    symbol,
                )
                continue

            bid_price = float(
                quote.bid_price or 0
            )

            ask_price = float(
                quote.ask_price or 0
            )

            bid_size = float(
                quote.bid_size or 0
            )

            ask_size = float(
                quote.ask_size or 0
            )

            midpoint = None
            spread = None
            spread_pct = None

            if bid_price > 0 and ask_price > 0:
                midpoint = (
                    bid_price + ask_price
                ) / 2

                spread = (
                    ask_price - bid_price
                )

                if midpoint > 0:
                    spread_pct = (
                        spread / midpoint
                    )

            records.append(
                {
                    "collection_timestamp": collection_time,
                    "quote_timestamp": quote.timestamp,
                    "symbol": symbol,
                    "bid_price": bid_price,
                    "ask_price": ask_price,
                    "bid_size": bid_size,
                    "ask_size": ask_size,
                    "mid_price": midpoint,
                    "spread": spread,
                    "spread_pct": spread_pct,
                }
            )

        dataframe = pd.DataFrame(records)

        if dataframe.empty:
            logger.warning(
                "The latest-quote request returned no usable records."
            )
            return dataframe

        dataframe["collection_timestamp"] = (
            pd.to_datetime(
                dataframe["collection_timestamp"],
                utc=True,
            )
        )

        dataframe["quote_timestamp"] = (
            pd.to_datetime(
                dataframe["quote_timestamp"],
                utc=True,
            )
        )

        logger.info(
            "Retrieved %s quotes at %s.",
            len(dataframe),
            collection_time.isoformat(),
        )

        for row in dataframe.itertuples(
            index=False
        ):
            logger.info(
                (
                    "QUOTE | %s | Bid: %.4f | Ask: %.4f | "
                    "Bid size: %.0f | Ask size: %.0f | "
                    "Spread: %s"
                ),
                row.symbol,
                row.bid_price,
                row.ask_price,
                row.bid_size,
                row.ask_size,
                (
                    f"{row.spread:.4f}"
                    if pd.notna(row.spread)
                    else "N/A"
                ),
            )

        return dataframe

    def append_quotes(
        self,
        dataframe: pd.DataFrame,
    ) -> Path:
        """
        Append quote records to a CSV file.
        """

        if dataframe.empty:
            raise ValueError(
                "Cannot store an empty quote DataFrame."
            )

        file_exists = self.output_path.exists()

        dataframe.to_csv(
            self.output_path,
            mode="a",
            header=not file_exists,
            index=False,
        )

        logger.info(
            "Appended %s quotes to %s.",
            len(dataframe),
            self.output_path,
        )

        return self.output_path

    def collect_once(
        self,
        symbols: Iterable[str] | None = None,
    ) -> pd.DataFrame:
        """
        Retrieve and save one batch of quotes.
        """

        quotes = self.fetch_latest_quotes(
            symbols=symbols
        )

        if not quotes.empty:
            self.append_quotes(quotes)

        return quotes

    def run_polling_loop(
        self,
        interval_seconds: int = 60,
        max_cycles: int | None = None,
        symbols: Iterable[str] | None = None,
    ) -> None:
        """
        Continuously retrieve and store quote batches.

        Parameters
        ----------
        interval_seconds:
            Seconds between quote requests.

        max_cycles:
            Optional number of cycles. Use None to continue until
            Control+C is pressed.

        symbols:
            Optional symbol universe.
        """

        if interval_seconds < 10:
            raise ValueError(
                "Polling interval must be at least 10 seconds."
            )

        cycle = 0

        logger.info(
            (
                "Starting quote polling | Interval: %s seconds | "
                "Maximum cycles: %s"
            ),
            interval_seconds,
            (
                max_cycles
                if max_cycles is not None
                else "unlimited"
            ),
        )

        try:
            while True:
                cycle += 1

                logger.info(
                    "Starting quote collection cycle %s.",
                    cycle,
                )

                try:
                    quotes = self.collect_once(
                        symbols=symbols
                    )

                    print(
                        f"\nQuote cycle {cycle}"
                    )

                    if quotes.empty:
                        print(
                            "No quotes were returned."
                        )
                    else:
                        print(
                            quotes[
                                [
                                    "symbol",
                                    "quote_timestamp",
                                    "bid_price",
                                    "ask_price",
                                    "spread",
                                ]
                            ].to_string(
                                index=False
                            )
                        )

                except Exception as error:
                    logger.exception(
                        "Quote collection cycle %s failed.",
                        cycle,
                    )

                    print(
                        f"\nCycle {cycle} failed: {error}"
                    )

                if (
                    max_cycles is not None
                    and cycle >= max_cycles
                ):
                    logger.info(
                        "Maximum quote cycles reached."
                    )
                    break

                time.sleep(interval_seconds)

        except KeyboardInterrupt:
            logger.info(
                "Quote polling stopped by the user."
            )

            print(
                "\nQuote polling stopped safely."
            )