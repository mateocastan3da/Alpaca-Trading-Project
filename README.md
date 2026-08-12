# Alpaca Systematic Trading System

A modular end-to-end systematic trading system built with **Python, Alpaca, pandas, Plotly, and Streamlit**.

The project integrates market-data collection, systematic signal generation, portfolio risk controls, historical backtesting, Alpaca paper-trading infrastructure, and an interactive monitoring dashboard.

**[Watch the video demo](https://drive.google.com/file/d/1yML4lTdwJiebiHBQRI7Tq8mENssmdCoh/view?usp=sharing)**

> **Project objective:** Build the infrastructure of a systematic trading workflow—from market-data ingestion and signal generation through risk management, backtesting, paper execution, and monitoring—rather than optimize a strategy solely to maximize historical returns.

---

## Dashboard

The Streamlit interface supports:

* Historical backtesting and performance analysis
* Alpaca paper-account monitoring
* Portfolio and position tracking
* Market quote monitoring
* Strategy signal and decision tracking
* Order-status monitoring

---

## System Architecture

```text
Market Data
    ↓
Indicators
    ↓
Signal Generation
    ↓
Momentum Ranking
    ↓
Risk Controls
    ↓
Position Sizing
    ↓
Backtest / Paper Execution
    ↓
Monitoring Dashboard
```

The project is separated into independent modules:

```text
backtest/     Historical simulation and performance metrics
data/         Alpaca historical data and live quote collection
strategy/     Indicators, signals, and momentum ranking
risk/         Position sizing and portfolio risk controls
execution/    Paper orders, strategy cycles, and order monitoring
ui/           Streamlit dashboard
utils/        Logging and testing utilities
```

---

## Core Features

* Historical market-data collection through Alpaca
* Continuous quote polling
* RSI, moving-average, ATR, momentum, and volatility calculations
* Systematic entry and exit signals
* Momentum-based opportunity ranking
* Volatility-based position sizing
* Portfolio and sector risk limits
* Historical backtesting
* Alpaca paper-account integration
* Paper-order execution infrastructure
* Order-status monitoring
* Streamlit monitoring dashboard

The system is configured for **Alpaca paper trading only**. API credentials are stored locally in `.env` and excluded from GitHub.

---

## Strategy

The project implements a **long-only, momentum-filtered RSI mean-reversion strategy**.

The strategy attempts to identify stocks that remain within a broader upward trend but have experienced temporary short-term weakness.

### Entry Conditions

A buy signal is generated when:

1. The 20-day moving average is above the 50-day moving average.
2. The stock price is above the 50-day moving average.
3. RSI falls below 40.
4. RSI subsequently crosses back above 40.
5. The trade passes portfolio risk checks.

The moving averages act as a **trend filter**, while the RSI crossover attempts to capture a recovery following a temporary pullback.

### Momentum Ranking

When multiple stocks generate signals simultaneously, opportunities are ranked using:

```text
Momentum Score =
0.50 × 20-Day Return
+ 0.30 × 60-Day Return
− 0.20 × 20-Day Annualized Volatility
```

The highest-ranked opportunities are evaluated first.

### Trading Universe

```text
AVGO, MU, PLTR, ORCL, LMT, NOC, RTX, GD, XOM, WMT
```

The universe provides exposure across semiconductors, technology, defense, energy, and consumer defensive equities.

---

## Risk Management

Position sizing is based on account equity and asset volatility.

```text
Risk Budget = Account Equity × 1%

Stop Distance = ATR × 2

Risk-Based Shares =
Risk Budget / Stop Distance
```

A maximum portfolio allocation is also applied:

```text
Maximum Position Value =
Account Equity × 10%
```

The final position size is the smaller of the volatility-based quantity and the maximum-position constraint.

### Default Risk Limits

* **Risk per trade:** 1%
* **Maximum position:** 10% of portfolio
* **Stop-loss:** 2 ATR
* **Profit target:** 3 ATR
* **Maximum open positions:** 6
* **Maximum positions per sector:** 2
* **Maximum sector exposure:** 20%
* **Direction:** Long-only

---

## Backtest Results & Diagnostics

The strategy was tested using historical Alpaca market data with **$100,000 of starting capital**.

| Metric           |     Result |
| ---------------- | ---------: |
| Final Equity     | $99,467.03 |
| Total Return     |     -0.53% |
| Maximum Drawdown |     -1.31% |
| Completed Trades |         11 |
| Hit Rate         |     63.64% |
| Average Win      |    $104.06 |
| Average Loss     |   -$315.34 |
| Profit Factor    |       0.58 |

The strategy generated a **63.6% win rate**, but average losses were approximately three times larger than average wins. As a result, the strategy produced a slightly negative overall return despite generating more winning than losing trades.

This suggests that the primary area for further research is **payoff structure and exit calibration**, rather than simply increasing signal frequency.

Parameters were intentionally **not optimized solely to improve the historical result**, reducing the temptation to overfit the strategy to one sample period.

Future testing can examine the robustness of:

* Stop placement
* Profit targets
* RSI thresholds
* Momentum weighting
* Trading-universe selection
* Transaction costs
* Out-of-sample performance

---

## Dashboard Modes

### Backtest

Displays:

* Portfolio return
* Final equity
* Maximum drawdown
* Hit rate
* Profit factor
* Equity curve
* Completed trades

### Paper Trading

Connects directly to the Alpaca paper account and displays:

* Cash
* Equity
* Portfolio value
* Buying power
* Current positions
* Unrealized P&L
* Open orders
* Account trading status

The dashboard is **read-only by default** and refreshing the interface does not submit orders.

### System Monitoring

Displays:

* Latest market quotes
* Recent signals
* Strategy decisions
* Continuous strategy-cycle status
* Order-status history

---

## Setup

Clone the repository and install dependencies:

```bash
git clone https://github.com/mateocastan3da/Alpaca-Trading-Project.git
cd Alpaca-Trading-Project

python3 -m venv .venv
source .venv/bin/activate

python -m pip install -r requirements.txt
```

Create a `.env` file in the project root:

```text
ALPACA_API_KEY=YOUR_PAPER_API_KEY
ALPACA_SECRET_KEY=YOUR_PAPER_SECRET_KEY
```

Launch the dashboard:

```bash
python -m streamlit run ui/dashboard.py --server.fileWatcherType none
```

Then open:

```text
http://localhost:8501
```

---

## Security & Safety

API credentials are never hard-coded.

The `.gitignore` excludes:

```text
.env
.venv/
__pycache__/
logs/
stored_data/
.vscode/
```

The Alpaca execution client is restricted to **paper trading**, and automatic strategy order submission is disabled by default:

```python
submit_orders=False
```

---

## Future Improvements

Planned extensions include:

* Benchmark comparison
* Sharpe and additional risk-adjusted performance metrics
* Transaction-cost and slippage modeling
* Parameter-sensitivity analysis
* Walk-forward and out-of-sample testing
* WebSocket market-data streaming
* Bracket orders
* Machine-learning signal research
* Automated deployment
