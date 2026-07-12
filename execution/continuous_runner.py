from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from config import DATA_DIRECTORY
from execution.order_monitor import OrderMonitor
from execution.strategy_runner import PaperStrategyRunner
from utils.logger import setup_logger


logger = setup_logger("continuous_runner")


class ContinuousPaperRunner:
    """
    Repeatedly run the paper strategy and monitor order states.

    Orders remain disabled when submit_orders=False.
    """

    def __init__(
        self,
        submit_orders: bool = False,
        interval_seconds: int = 300,
    ) -> None:
        if interval_seconds < 60:
            raise ValueError(
                "The strategy interval must be at least 60 seconds."
            )

        self.submit_orders = submit_orders
        self.interval_seconds = interval_seconds

        self.strategy_runner = PaperStrategyRunner(
            submit_orders=submit_orders
        )

        self.order_monitor = OrderMonitor()

        self.status_path: Path = (
            DATA_DIRECTORY / "system_status.csv"
        )

        self.running = False

        logger.info(
            (
                "Continuous paper runner initialized | "
                "Submit orders: %s | Interval: %s seconds"
            ),
            submit_orders,
            interval_seconds,
        )

    def run_cycle(
        self,
        cycle_number: int,
    ) -> dict[str, Any]:
        """
        Run one strategy cycle and one order-monitoring cycle.
        """

        started_at = datetime.now(
            timezone.utc
        )

        logger.info(
            "Starting continuous cycle %s.",
            cycle_number,
        )

        strategy_result: dict[str, Any] | None = None
        monitor_result: dict[str, pd.DataFrame] | None = None
        cycle_error: str | None = None

        try:
            strategy_result = (
                self.strategy_runner.run_once()
            )

            monitor_result = (
                self.order_monitor.check_once()
            )

        except Exception as error:
            cycle_error = str(error)

            logger.exception(
                "Continuous cycle %s failed.",
                cycle_number,
            )

        completed_at = datetime.now(
            timezone.utc
        )

        decisions_count = 0
        actionable_count = 0
        submitted_count = 0
        changed_orders_count = 0

        if strategy_result is not None:
            decisions = strategy_result[
                "decisions"
            ]

            decisions_count = len(decisions)

            if not decisions.empty:
                actionable_count = int(
                    decisions["action"]
                    .isin(["buy", "sell"])
                    .sum()
                )

                submitted_count = int(
                    decisions["submitted"]
                    .fillna(False)
                    .astype(bool)
                    .sum()
                )

        if monitor_result is not None:
            changed_orders_count = len(
                monitor_result[
                    "changed_orders"
                ]
            )

        status_record = pd.DataFrame(
            [
                {
                    "cycle_number": cycle_number,
                    "started_at": started_at,
                    "completed_at": completed_at,
                    "submit_orders": (
                        self.submit_orders
                    ),
                    "decisions_count": (
                        decisions_count
                    ),
                    "actionable_count": (
                        actionable_count
                    ),
                    "submitted_orders": (
                        submitted_count
                    ),
                    "order_status_changes": (
                        changed_orders_count
                    ),
                    "success": cycle_error is None,
                    "error": cycle_error,
                }
            ]
        )

        self._append_system_status(
            status_record
        )

        return {
            "strategy_result": strategy_result,
            "monitor_result": monitor_result,
            "status": status_record,
        }

    def run(
        self,
        max_cycles: int | None = None,
    ) -> None:
        """
        Run continuously until stopped with Control+C.

        Use max_cycles for a limited test.
        """

        if (
            max_cycles is not None
            and max_cycles < 1
        ):
            raise ValueError(
                "max_cycles must be at least one."
            )

        self.running = True
        cycle_number = 0

        logger.info(
            (
                "Continuous paper system started | "
                "Orders enabled: %s | Maximum cycles: %s"
            ),
            self.submit_orders,
            (
                max_cycles
                if max_cycles is not None
                else "unlimited"
            ),
        )

        try:
            while self.running:
                cycle_number += 1

                result = self.run_cycle(
                    cycle_number=cycle_number
                )

                status = result["status"].iloc[0]

                print(
                    f"\nPAPER CYCLE {cycle_number}"
                )
                print(
                    "----------------"
                )
                print(
                    f"Successful: {status['success']}"
                )
                print(
                    "Actionable decisions: "
                    f"{status['actionable_count']}"
                )
                print(
                    "Orders submitted: "
                    f"{status['submitted_orders']}"
                )
                print(
                    "Order status changes: "
                    f"{status['order_status_changes']}"
                )

                if status["error"]:
                    print(
                        f"Error: {status['error']}"
                    )

                if (
                    max_cycles is not None
                    and cycle_number >= max_cycles
                ):
                    logger.info(
                        "Maximum strategy cycles reached."
                    )
                    break

                print(
                    "\nWaiting "
                    f"{self.interval_seconds} seconds..."
                )

                time.sleep(
                    self.interval_seconds
                )

        except KeyboardInterrupt:
            logger.info(
                "Continuous paper system stopped by the user."
            )

            print(
                "\nContinuous paper system stopped safely."
            )

        finally:
            self.running = False

    def stop(self) -> None:
        """
        Request that the loop stop after the current cycle.
        """

        self.running = False

        logger.info(
            "Stop requested for continuous paper runner."
        )

    def _append_system_status(
        self,
        dataframe: pd.DataFrame,
    ) -> None:
        """
        Append cycle status to a CSV file.
        """

        file_exists = self.status_path.exists()

        dataframe.to_csv(
            self.status_path,
            mode="a",
            header=not file_exists,
            index=False,
        )