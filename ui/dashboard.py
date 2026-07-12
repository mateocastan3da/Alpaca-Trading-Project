from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from backtest.engine import BacktestEngine
from backtest.metrics import calculate_performance_metrics
from config import DATA_DIRECTORY, settings
from execution.trading_service import TradingService
from strategy.indicators import add_indicators
from strategy.signals import generate_signals, rank_daily_signals
from utils.logger import setup_logger
from utils.sample_data import create_sample_data


logger = setup_logger("dashboard")


st.set_page_config(
    page_title="Alpaca Trading System",
    page_icon="📈",
    layout="wide",
)


def initialize_session_state() -> None:
    """
    Initialize dashboard variables that persist between reruns.
    """

    defaults = {
        "strategy_running": False,
        "backtest_result": None,
        "backtest_metrics": None,
        "backtest_data_source": None,
        "paper_snapshot": None,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def format_currency(
    value: float | int | None,
) -> str:
    """
    Format a numeric value as U.S. currency.
    """

    if value is None or pd.isna(value):
        return "N/A"

    return f"${float(value):,.2f}"


@st.cache_data(
    ttl=15,
    show_spinner=False,
)
def read_csv_safely(
    file_path: Path,
    date_columns: list[str] | None = None,
    max_rows: int = 500,
) -> pd.DataFrame:
    """
    Read a CSV safely and keep only the most recent rows.

    Results are cached for 15 seconds to prevent the dashboard from
    repeatedly loading the same files during every Streamlit rerun.
    """

    if not file_path.exists():
        return pd.DataFrame()

    try:
        dataframe = pd.read_csv(file_path)

        if len(dataframe) > max_rows:
            dataframe = dataframe.tail(
                max_rows
            ).copy()

        if date_columns:
            for column in date_columns:
                if column in dataframe.columns:
                    dataframe[column] = pd.to_datetime(
                        dataframe[column],
                        utc=True,
                        errors="coerce",
                    )

        return dataframe

    except Exception as error:
        logger.exception(
            "Could not read dashboard CSV file: %s",
            file_path,
        )

        st.warning(
            f"Could not read {file_path.name}: {error}"
        )

        return pd.DataFrame()


def load_historical_data() -> tuple[pd.DataFrame, str]:
    """
    Load real Alpaca historical bars when available.

    Fall back to synthetic data if the historical file is unavailable.
    """

    historical_path = (
        DATA_DIRECTORY / "historical_bars.csv"
    )

    required_columns = {
        "symbol",
        "timestamp",
        "open",
        "high",
        "low",
        "close",
        "volume",
    }

    historical_data = read_csv_safely(
        historical_path,
        date_columns=["timestamp"],
        max_rows=50_000,
    )

    if (
        not historical_data.empty
        and required_columns.issubset(
            historical_data.columns
        )
    ):
        historical_data = (
            historical_data.dropna(
                subset=["timestamp"]
            )
        )

        return (
            historical_data,
            "Alpaca historical data",
        )

    return (
        create_sample_data(),
        "Synthetic offline data",
    )


def run_backtest(
    initial_capital: float,
) -> tuple[Any, dict[str, float | int], str]:
    """
    Run the complete backtest pipeline.
    """

    raw_data, source_name = (
        load_historical_data()
    )

    indicator_data = add_indicators(
        raw_data
    )

    signal_data = generate_signals(
        indicator_data
    )

    ranked_data = rank_daily_signals(
        signal_data
    )

    engine = BacktestEngine(
        initial_capital=initial_capital
    )

    result = engine.run(
        ranked_data
    )

    metrics = calculate_performance_metrics(
        initial_capital=result.initial_capital,
        final_equity=result.final_equity,
        trades=result.trades,
        equity_curve=result.equity_curve,
    )

    result.trades.to_csv(
        DATA_DIRECTORY / "backtest_trades.csv",
        index=False,
    )

    result.equity_curve.to_csv(
        DATA_DIRECTORY / "equity_curve.csv",
        index=False,
    )

    return result, metrics, source_name


def render_sidebar() -> tuple[str, float]:
    """
    Render dashboard controls.
    """

    with st.sidebar:
        st.header("System Controls")

        mode = st.selectbox(
            "Mode",
            options=[
                "Backtest",
                "Paper Trading",
                "System Monitoring",
            ],
        )

        initial_capital = st.number_input(
            "Backtest starting capital",
            min_value=10_000.0,
            max_value=10_000_000.0,
            value=float(
                settings.initial_capital
            ),
            step=10_000.0,
        )

        st.divider()

        start_column, stop_column = (
            st.columns(2)
        )

        with start_column:
            if st.button(
                "Start",
                width="stretch",
            ):
                st.session_state.strategy_running = (
                    True
                )

        with stop_column:
            if st.button(
                "Stop",
                width="stretch",
            ):
                st.session_state.strategy_running = (
                    False
                )

        st.divider()

        st.subheader("Universe")

        st.write(
            ", ".join(settings.symbols)
        )

        st.caption(
            "The Start and Stop buttons currently control "
            "dashboard status only. They do not submit or "
            "cancel Alpaca orders."
        )

        st.divider()

        st.subheader("Safety")

        st.write("Paper account only")
        st.write(
            "Order submission disabled by default"
        )

    return mode, float(initial_capital)


def render_system_header(
    mode: str,
) -> None:
    """
    Display the dashboard title and system status.
    """

    st.title(
        "Alpaca Systematic Trading Dashboard"
    )

    running = (
        st.session_state.strategy_running
    )

    status_text = (
        "Running"
        if running
        else "Stopped"
    )

    status_icon = (
        "🟢"
        if running
        else "🔴"
    )

    first, second, third = st.columns(3)

    with first:
        st.metric(
            "System Status",
            f"{status_icon} {status_text}",
        )

    with second:
        st.metric(
            "Current Mode",
            mode,
        )

    with third:
        st.metric(
            "Configured Assets",
            len(settings.symbols),
        )


def render_strategy_description() -> None:
    """
    Display the strategy rules and risk configuration.
    """

    with st.expander(
        "Strategy and risk configuration",
        expanded=False,
    ):
        st.markdown(
            """
            **Strategy:** Momentum-filtered RSI mean reversion.

            The system looks for temporary weakness inside a broader
            upward trend. A stock qualifies for a buy when:

            - its 20-day moving average is above its 50-day moving average;
            - its price remains above the 50-day moving average;
            - RSI crosses from below 40 back above 40.

            Eligible stocks are ranked by momentum. Position size is based
            on volatility using ATR, while also enforcing a maximum
            portfolio allocation per asset.
            """
        )

        configuration = pd.DataFrame(
            {
                "Parameter": [
                    "Stock universe",
                    "RSI period",
                    "RSI entry level",
                    "RSI exit level",
                    "Short moving average",
                    "Long moving average",
                    "ATR period",
                    "Risk per trade",
                    "Maximum position",
                    "Stop distance",
                    "Profit target",
                    "Maximum positions",
                    "Maximum positions per sector",
                    "Maximum sector exposure",
                    "Maximum holding period",
                ],
                "Value": [
                    ", ".join(
                        settings.symbols
                    ),
                    str(
                        settings.rsi_period
                    ),
                    str(
                        settings.rsi_entry_level
                    ),
                    str(
                        settings.rsi_exit_level
                    ),
                    str(
                        settings.short_sma_period
                    ),
                    str(
                        settings.long_sma_period
                    ),
                    str(
                        settings.atr_period
                    ),
                    (
                        f"{settings.risk_per_trade:.1%}"
                    ),
                    (
                        f"{settings.max_position_pct:.1%}"
                    ),
                    (
                        f"{settings.stop_atr_multiple} ATR"
                    ),
                    (
                        f"{settings.target_atr_multiple} ATR"
                    ),
                    str(
                        settings.max_open_positions
                    ),
                    str(
                        settings.max_positions_per_sector
                    ),
                    (
                        f"{settings.max_sector_exposure:.1%}"
                    ),
                    (
                        f"{settings.max_holding_days} "
                        "trading days"
                    ),
                ],
            }
        )

        configuration["Value"] = (
            configuration["Value"].astype(
                str
            )
        )

        st.dataframe(
            configuration,
            width="stretch",
            hide_index=True,
        )


def render_backtest_metrics(
    metrics: dict[str, float | int],
) -> None:
    """
    Display main backtest metrics.
    """

    first_row = st.columns(5)

    first_row[0].metric(
        "Final Equity",
        format_currency(
            metrics["final_equity"]
        ),
    )

    first_row[1].metric(
        "Total Return",
        (
            f"{float(metrics['total_return']):.2%}"
        ),
    )

    first_row[2].metric(
        "Maximum Drawdown",
        (
            f"{float(metrics['maximum_drawdown']):.2%}"
        ),
    )

    first_row[3].metric(
        "Completed Trades",
        int(
            metrics["number_of_trades"]
        ),
    )

    first_row[4].metric(
        "Hit Rate",
        (
            f"{float(metrics['hit_rate']):.2%}"
        ),
    )

    second_row = st.columns(4)

    second_row[0].metric(
        "Average Trade P&L",
        format_currency(
            metrics["average_trade_pnl"]
        ),
    )

    second_row[1].metric(
        "Average Win",
        format_currency(
            metrics["average_win"]
        ),
    )

    second_row[2].metric(
        "Average Loss",
        format_currency(
            metrics["average_loss"]
        ),
    )

    profit_factor = float(
        metrics["profit_factor"]
    )

    profit_factor_text = (
        "∞"
        if profit_factor == float("inf")
        else f"{profit_factor:.2f}"
    )

    second_row[3].metric(
        "Profit Factor",
        profit_factor_text,
    )


def render_equity_charts(
    equity_curve: pd.DataFrame,
) -> None:
    """
    Display equity and drawdown charts.
    """

    if equity_curve.empty:
        st.warning(
            "No equity-curve data is available."
        )
        return

    chart_data = equity_curve.copy()

    chart_data["timestamp"] = (
        pd.to_datetime(
            chart_data["timestamp"],
            utc=True,
            errors="coerce",
        )
    )

    chart_data["equity"] = (
        pd.to_numeric(
            chart_data["equity"],
            errors="coerce",
        )
    )

    chart_data = chart_data.dropna(
        subset=[
            "timestamp",
            "equity",
        ]
    )

    st.subheader(
        "Portfolio equity curve"
    )

    equity_figure = px.line(
        chart_data,
        x="timestamp",
        y="equity",
        labels={
            "timestamp": "Date",
            "equity": "Account Equity",
        },
        title=(
            "Account Equity Through Time"
        ),
    )

    st.plotly_chart(
        equity_figure,
        width="stretch",
    )

    drawdown_data = chart_data[
        [
            "timestamp",
            "equity",
        ]
    ].copy()

    drawdown_data["rolling_peak"] = (
        drawdown_data[
            "equity"
        ].cummax()
    )

    drawdown_data["drawdown"] = (
        drawdown_data["equity"]
        / drawdown_data["rolling_peak"]
        - 1
    )

    st.subheader(
        "Portfolio drawdown"
    )

    drawdown_figure = px.area(
        drawdown_data,
        x="timestamp",
        y="drawdown",
        labels={
            "timestamp": "Date",
            "drawdown": "Drawdown",
        },
        title=(
            "Portfolio Drawdown Through Time"
        ),
    )

    st.plotly_chart(
        drawdown_figure,
        width="stretch",
    )


def render_trade_table(
    trades: pd.DataFrame,
) -> None:
    """
    Display completed backtest trades.
    """

    st.subheader(
        "Completed trades"
    )

    if trades.empty:
        st.info(
            "No completed trades were generated."
        )
        return

    display_trades = trades.copy()

    for column in [
        "entry_date",
        "exit_date",
    ]:
        if column in display_trades.columns:
            display_trades[column] = (
                pd.to_datetime(
                    display_trades[column],
                    errors="coerce",
                ).dt.date
            )

    for column in [
        "entry_price",
        "exit_price",
        "pnl",
    ]:
        if column in display_trades.columns:
            display_trades[column] = (
                pd.to_numeric(
                    display_trades[column],
                    errors="coerce",
                ).round(2)
            )

    if (
        "return_pct"
        in display_trades.columns
    ):
        display_trades[
            "return_pct"
        ] = (
            pd.to_numeric(
                display_trades[
                    "return_pct"
                ],
                errors="coerce",
            )
            * 100
        ).round(2)

    display_trades = (
        display_trades.rename(
            columns={
                "symbol": "Symbol",
                "entry_date": (
                    "Entry Date"
                ),
                "exit_date": (
                    "Exit Date"
                ),
                "entry_price": (
                    "Entry Price"
                ),
                "exit_price": (
                    "Exit Price"
                ),
                "quantity": "Quantity",
                "exit_reason": (
                    "Exit Reason"
                ),
                "days_held": (
                    "Days Held"
                ),
                "pnl": "P&L",
                "return_pct": (
                    "Return %"
                ),
            }
        )
    )

    st.dataframe(
        display_trades,
        width="stretch",
        hide_index=True,
    )

    st.download_button(
        "Download trade history",
        data=trades.to_csv(
            index=False
        ),
        file_name=(
            "backtest_trades.csv"
        ),
        mime="text/csv",
    )


def render_backtest_mode(
    initial_capital: float,
) -> None:
    """
    Render backtest mode.
    """

    st.header("Backtest")

    if st.button(
        "Run Backtest",
        type="primary",
    ):
        with st.spinner(
            "Running indicators, signals, "
            "risk checks, and backtest..."
        ):
            try:
                (
                    result,
                    metrics,
                    source_name,
                ) = run_backtest(
                    initial_capital
                )

                st.session_state[
                    "backtest_result"
                ] = result

                st.session_state[
                    "backtest_metrics"
                ] = metrics

                st.session_state[
                    "backtest_data_source"
                ] = source_name

                st.success(
                    "Backtest completed using "
                    f"{source_name}."
                )

            except Exception as error:
                logger.exception(
                    "Dashboard backtest failed."
                )

                st.error(
                    f"Backtest failed: {error}"
                )

    result = st.session_state[
        "backtest_result"
    ]

    metrics = st.session_state[
        "backtest_metrics"
    ]

    if (
        result is None
        or metrics is None
    ):
        st.info(
            "Click **Run Backtest** "
            "to generate results."
        )
        return

    st.caption(
        "Data source: "
        f"{st.session_state['backtest_data_source']}"
    )

    render_backtest_metrics(
        metrics
    )

    render_equity_charts(
        result.equity_curve
    )

    render_trade_table(
        result.trades
    )


def render_account_metrics(
    account: dict[str, Any],
) -> None:
    """
    Display paper-account metrics.
    """

    columns = st.columns(5)

    columns[0].metric(
        "Cash",
        format_currency(
            account.get("cash")
        ),
    )

    columns[1].metric(
        "Equity",
        format_currency(
            account.get("equity")
        ),
    )

    columns[2].metric(
        "Portfolio Value",
        format_currency(
            account.get(
                "portfolio_value"
            )
        ),
    )

    columns[3].metric(
        "Buying Power",
        format_currency(
            account.get(
                "buying_power"
            )
        ),
    )

    columns[4].metric(
        "Trading Blocked",
        str(
            account.get(
                "trading_blocked"
            )
        ),
    )


def render_positions(
    positions: list[dict[str, Any]],
) -> None:
    """
    Display current Alpaca positions.
    """

    st.subheader(
        "Current positions and P&L"
    )

    if not positions:
        st.info(
            "There are no open paper positions."
        )
        return

    dataframe = pd.DataFrame(
        positions
    )

    st.dataframe(
        dataframe,
        width="stretch",
        hide_index=True,
    )


def render_open_orders(
    open_orders: list[dict[str, Any]],
) -> None:
    """
    Display currently open Alpaca orders.
    """

    st.subheader(
        "Open orders"
    )

    if not open_orders:
        st.info(
            "There are no open paper orders."
        )
        return

    dataframe = pd.DataFrame(
        open_orders
    )

    st.dataframe(
        dataframe,
        width="stretch",
        hide_index=True,
    )


def render_paper_mode() -> None:
    """
    Display the Alpaca paper account.
    """

    st.header("Paper Trading")

    st.warning(
        "This dashboard is read-only. "
        "Refreshing does not submit orders."
    )

    if st.button(
        "Refresh Alpaca Account",
        type="primary",
    ):
        with st.spinner(
            "Connecting to Alpaca "
            "paper trading..."
        ):
            try:
                trading_service = (
                    TradingService()
                )

                snapshot = (
                    trading_service
                    .system_snapshot()
                )

                st.session_state[
                    "paper_snapshot"
                ] = snapshot

                st.success(
                    "Connected to Alpaca "
                    "paper trading."
                )

            except Exception as error:
                logger.exception(
                    "Dashboard Alpaca "
                    "connection failed."
                )

                st.session_state[
                    "paper_snapshot"
                ] = None

                st.error(
                    "Alpaca connection "
                    f"failed: {error}"
                )

    snapshot = st.session_state[
        "paper_snapshot"
    ]

    if snapshot is None:
        st.info(
            "Press **Refresh Alpaca Account** "
            "to load current paper-account "
            "information."
        )
        return

    render_account_metrics(
        snapshot["account"]
    )

    render_positions(
        snapshot["positions"]
    )

    render_open_orders(
        snapshot["open_orders"]
    )


def render_recent_signals() -> None:
    """
    Display the most recent signal row for every symbol.
    """

    st.subheader(
        "Recent signals"
    )

    signal_path = (
        DATA_DIRECTORY
        / "recent_signals.csv"
    )

    signals = read_csv_safely(
        signal_path,
        date_columns=[
            "cycle_timestamp",
            "bar_timestamp",
        ],
        max_rows=500,
    )

    if signals.empty:
        st.info(
            "No paper-strategy signal "
            "history is available."
        )
        return

    latest_signals = (
        signals
        .sort_values(
            "cycle_timestamp"
        )
        .groupby(
            "symbol",
            as_index=False,
        )
        .tail(1)
        .sort_values(
            "symbol"
        )
    )

    preferred_columns = [
        "cycle_timestamp",
        "bar_timestamp",
        "symbol",
        "close",
        "bid_price",
        "ask_price",
        "rsi",
        "atr",
        "momentum_score",
        "buy_signal",
        "technical_exit_signal",
        "signal_rank",
    ]

    available_columns = [
        column
        for column
        in preferred_columns
        if column
        in latest_signals.columns
    ]

    st.dataframe(
        latest_signals[
            available_columns
        ],
        width="stretch",
        hide_index=True,
    )


def render_paper_decisions() -> None:
    """
    Display recent paper-strategy decisions.
    """

    st.subheader(
        "Recent strategy decisions"
    )

    decision_path = (
        DATA_DIRECTORY
        / "paper_cycle_decisions.csv"
    )

    decisions = read_csv_safely(
        decision_path,
        date_columns=[
            "cycle_timestamp",
        ],
        max_rows=500,
    )

    if decisions.empty:
        st.info(
            "No paper-cycle decisions "
            "are available."
        )
        return

    recent_decisions = (
        decisions
        .sort_values(
            "cycle_timestamp"
        )
        .tail(50)
    )

    st.dataframe(
        recent_decisions,
        width="stretch",
        hide_index=True,
    )


def render_order_history() -> None:
    """
    Display order-status monitoring history.
    """

    st.subheader(
        "Order-status history"
    )

    order_path = (
        DATA_DIRECTORY
        / "order_status_history.csv"
    )

    order_history = read_csv_safely(
        order_path,
        date_columns=[
            "collection_timestamp",
            "submitted_at",
            "filled_at",
        ],
        max_rows=500,
    )

    if order_history.empty:
        st.info(
            "No order-status history "
            "is available."
        )
        return

    recent_orders = (
        order_history
        .sort_values(
            "collection_timestamp"
        )
        .tail(50)
    )

    st.dataframe(
        recent_orders,
        width="stretch",
        hide_index=True,
    )


def render_system_cycles() -> None:
    """
    Display continuous strategy-cycle status.
    """

    st.subheader(
        "System-cycle history"
    )

    status_path = (
        DATA_DIRECTORY
        / "system_status.csv"
    )

    system_status = read_csv_safely(
        status_path,
        date_columns=[
            "started_at",
            "completed_at",
        ],
        max_rows=500,
    )

    if system_status.empty:
        st.info(
            "No continuous-system cycle "
            "history is available."
        )
        return

    latest_status = (
        system_status
        .sort_values(
            "completed_at"
        )
        .tail(50)
    )

    latest_row = (
        latest_status.iloc[-1]
    )

    summary_columns = st.columns(4)

    summary_columns[0].metric(
        "Last Cycle",
        int(
            latest_row[
                "cycle_number"
            ]
        ),
    )

    summary_columns[1].metric(
        "Successful",
        str(
            latest_row[
                "success"
            ]
        ),
    )

    summary_columns[2].metric(
        "Actionable Decisions",
        int(
            latest_row[
                "actionable_count"
            ]
        ),
    )

    summary_columns[3].metric(
        "Orders Submitted",
        int(
            latest_row[
                "submitted_orders"
            ]
        ),
    )

    st.dataframe(
        latest_status,
        width="stretch",
        hide_index=True,
    )


def render_live_quotes() -> None:
    """
    Display the latest collected quote for every symbol.
    """

    st.subheader(
        "Latest collected quotes"
    )

    quotes_path = (
        DATA_DIRECTORY
        / "live_quotes.csv"
    )

    quotes = read_csv_safely(
        quotes_path,
        date_columns=[
            "collection_timestamp",
            "quote_timestamp",
        ],
        max_rows=500,
    )

    if quotes.empty:
        st.info(
            "No live quote history "
            "is available."
        )
        return

    latest_quotes = (
        quotes
        .sort_values(
            "collection_timestamp"
        )
        .groupby(
            "symbol",
            as_index=False,
        )
        .tail(1)
        .sort_values(
            "symbol"
        )
    )

    st.dataframe(
        latest_quotes,
        width="stretch",
        hide_index=True,
    )


def render_monitoring_mode() -> None:
    """
    Display system monitoring data.
    """

    st.header(
        "System Monitoring"
    )

    st.caption(
        "This section reads the CSV logs produced "
        "by the quote collector and continuous "
        "paper-strategy runner."
    )

    if st.button(
        "Refresh Monitoring Data"
    ):
        st.cache_data.clear()
        st.rerun()

    render_system_cycles()

    st.divider()

    render_live_quotes()

    st.divider()

    render_recent_signals()

    st.divider()

    render_paper_decisions()

    st.divider()

    render_order_history()


def main() -> None:
    """
    Run the Streamlit dashboard.
    """

    initialize_session_state()

    mode, initial_capital = (
        render_sidebar()
    )

    render_system_header(
        mode
    )

    render_strategy_description()

    if mode == "Backtest":
        render_backtest_mode(
            initial_capital
        )

    elif mode == "Paper Trading":
        render_paper_mode()

    else:
        render_monitoring_mode()


if __name__ == "__main__":
    main()