from __future__ import annotations

from execution.continuous_runner import ContinuousPaperRunner
from utils.logger import setup_logger


logger = setup_logger("main")


def main() -> None:
    """
    Test two continuous paper-strategy cycles.

    Order submission remains disabled.
    """

    try:
        runner = ContinuousPaperRunner(
            submit_orders=False,
            interval_seconds=60,
        )

        print(
            "\nCONTINUOUS PAPER STRATEGY TEST"
        )
        print(
            "------------------------------"
        )
        print(
            "Mode: DRY RUN"
        )
        print(
            "Orders enabled: False"
        )
        print(
            "Cycles: 2"
        )
        print(
            "Interval: 60 seconds"
        )
        print(
            "No orders will be submitted.\n"
        )

        runner.run(
            max_cycles=2
        )

        print(
            "\nContinuous strategy test completed."
        )
        print(
            "No orders were submitted."
        )
        print(
            "\nGenerated or updated:"
            "\n- stored_data/recent_signals.csv"
            "\n- stored_data/paper_cycle_decisions.csv"
            "\n- stored_data/order_status_history.csv"
            "\n- stored_data/system_status.csv"
        )

    except Exception as error:
        logger.exception(
            "Continuous paper strategy test failed."
        )

        print(
            "\nContinuous paper strategy test failed."
        )
        print(
            f"Error: {error}"
        )


if __name__ == "__main__":
    main()