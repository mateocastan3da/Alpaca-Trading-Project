from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest

from config import DATA_DIRECTORY
from execution.order_manager import OrderManager
from utils.logger import setup_logger


logger = setup_logger("order_monitor")


class OrderMonitor:
    """
    Retrieve Alpaca paper-order states and record changes.

    The monitor does not submit or cancel orders.
    """

    def __init__(
        self,
        output_filename: str = "order_status_history.csv",
    ) -> None:
        self.order_manager = OrderManager()

        self.output_path: Path = (
            DATA_DIRECTORY / output_filename
        )

        self.latest_status_by_order: dict[str, str] = {}

        logger.info("Order monitor initialized.")

    def fetch_all_orders(
        self,
        limit: int = 100,
    ) -> pd.DataFrame:
        """
        Retrieve recent paper orders in any state.
        """

        if limit < 1:
            raise ValueError(
                "Order-query limit must be at least one."
            )

        request = GetOrdersRequest(
            status=QueryOrderStatus.ALL,
            limit=limit,
            nested=True,
        )

        try:
            raw_orders = (
                self.order_manager.client.get_orders(
                    filter=request
                )
            )

        except Exception as error:
            logger.exception(
                "Could not retrieve recent Alpaca orders."
            )

            raise RuntimeError(
                "Failed to retrieve recent paper orders."
            ) from error

        collection_timestamp = datetime.now(
            timezone.utc
        )

        records: list[dict[str, Any]] = []

        for raw_order in raw_orders:
            order = (
                self.order_manager._convert_order(
                    raw_order
                )
            )

            records.append(
                {
                    "collection_timestamp": (
                        collection_timestamp
                    ),
                    "order_id": order.order_id,
                    "client_order_id": (
                        order.client_order_id
                    ),
                    "symbol": order.symbol,
                    "side": order.side,
                    "quantity": order.quantity,
                    "filled_quantity": (
                        order.filled_quantity
                    ),
                    "filled_average_price": (
                        order.filled_average_price
                    ),
                    "order_type": order.order_type,
                    "status": order.status,
                    "submitted_at": order.submitted_at,
                    "filled_at": order.filled_at,
                }
            )

        dataframe = pd.DataFrame(records)

        if dataframe.empty:
            logger.info(
                "No recent paper orders were returned."
            )
            return dataframe

        return dataframe

    def identify_status_changes(
        self,
        orders: pd.DataFrame,
    ) -> pd.DataFrame:
        """
        Return orders whose status changed since the previous check.
        """

        if orders.empty:
            return orders.copy()

        changed_records: list[dict[str, Any]] = []

        for row in orders.to_dict(
            orient="records"
        ):
            order_id = str(row["order_id"])
            current_status = str(row["status"])

            previous_status = (
                self.latest_status_by_order.get(
                    order_id
                )
            )

            if previous_status != current_status:
                changed_record = row.copy()

                changed_record["previous_status"] = (
                    previous_status
                )

                changed_records.append(
                    changed_record
                )

                self.latest_status_by_order[
                    order_id
                ] = current_status

                logger.info(
                    (
                        "ORDER STATUS | %s | %s | "
                        "%s -> %s | Filled: %s/%s"
                    ),
                    row["symbol"],
                    order_id,
                    previous_status or "new",
                    current_status,
                    row["filled_quantity"],
                    row["quantity"],
                )

        return pd.DataFrame(
            changed_records
        )

    def append_status_history(
        self,
        changed_orders: pd.DataFrame,
    ) -> None:
        """
        Append changed order states to a CSV file.
        """

        if changed_orders.empty:
            return

        file_exists = self.output_path.exists()

        changed_orders.to_csv(
            self.output_path,
            mode="a",
            header=not file_exists,
            index=False,
        )

        logger.info(
            "Saved %s order-status changes to %s.",
            len(changed_orders),
            self.output_path,
        )

    def check_once(self) -> dict[str, pd.DataFrame]:
        """
        Perform one complete order-status check.
        """

        all_orders = self.fetch_all_orders()

        changed_orders = (
            self.identify_status_changes(
                all_orders
            )
        )

        self.append_status_history(
            changed_orders
        )

        return {
            "all_orders": all_orders,
            "changed_orders": changed_orders,
        }