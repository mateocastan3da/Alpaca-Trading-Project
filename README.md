# Alpaca Systematic Trading System

A modular systematic trading system built with **Python, Alpaca, pandas, Plotly, and Streamlit**.

[Watch the video demo](https://drive.google.com/file/d/1yML4lTdwJiebiHBQRI7Tq8mENssmdCoh/view?usp=sharing)

The project combines real market data, systematic signal generation, portfolio risk controls, historical backtesting, Alpaca paper-trading infrastructure, and a Streamlit monitoring dashboard.

## Core Features

* Historical market-data collection through Alpaca
* Continuous quote polling
* RSI, moving-average, ATR, momentum, and volatility calculations
* Systematic buy and exit signals
* Volatility-based position sizing
* Portfolio and sector risk limits
* Historical backtesting
* Alpaca paper-account monitoring
* Paper-order execution infrastructure
* Order-status monitoring
* Streamlit dashboard

The system is configured for **Alpaca paper trading only**. API credentials are stored locally in `.env` and excluded from GitHub.

---

## Strategy

The project uses a **long-only, momentum-filtered RSI mean-reversion strategy**.

The idea is to identify stocks that remain in a broader upward trend but experience temporary short-term weakness.

A buy signal is generated when:

1. The 20-day moving average is above the 50-day moving average.
2. The stock price is above the 50-day moving average.
3. RSI falls below 40.
4. RSI then crosses back above 40.
5. The trade passes portfolio risk checks.

The moving averages act as a trend filter, while the RSI crossover attempts to capture a rebound after a temporary pullback.

### Momentum Ranking

If several stocks generate signals at the same time, they are ranked using:

```text
Momentum Score =
0.50 × 20-Day Return
+ 0.30 × 60-Day Return
− 0.20 × 20-Day Annualized Volatility
```

The highest-ranked opportunities are evaluated first.

### Trading Universe

The current universe is:

```text
AVGO, MU, PLTR, ORCL, LMT, NOC, RTX, GD, XOM, WMT
```

This provides exposure across technology, semiconductors, defense, energy, and consumer defensive stocks.

---

## Risk Management

Position sizes are based on account equity and stock volatility.

```text
Risk Budget = Account Equity × 1%

Stop Distance = ATR × 2

Risk-Based Shares =
Risk Budget / Stop Distance
```

The system also applies a maximum position cap:

```text
Maximum Position Value =
Account Equity × 10%
```

The final position size is the smaller of the volatility-based quantity and the 10% portfolio cap.

### Default Limits

* Risk per trade: **1%**
* Maximum position: **10%**
* Stop-loss: **2 ATR**
* Profit target: **3 ATR**
* Maximum open positions: **6**
* Maximum positions per sector: **2**
* Maximum sector exposure: **20%**
* Long-only

---

## System Architecture

```text
Market Data
    ↓
Indicators
    ↓
Signals
    ↓
Risk Management
    ↓
Position Sizing
    ↓
Backtest / Paper Execution
    ↓
Monitoring Dashboard
```

The project is separated into modules:

```text
backtest/    Historical simulation and performance metrics
data/        Alpaca historical data and live quote collection
strategy/    Indicators, signals, and momentum ranking
risk/        Position sizing and portfolio risk controls
execution/   Paper orders, strategy cycles, and order monitoring
ui/          Streamlit dashboard
utils/       Logging and testing utilities
```

---

## Backtest Results

The strategy was tested using real historical Alpaca data with **$100,000** of starting capital.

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

The strategy generated more winning trades than losing trades, but the average loss was substantially larger than the average win. As a result, overall performance was slightly negative.

The parameters were intentionally **not optimized simply to improve the historical result**. This leaves room for further research into stop placement, profit targets, RSI thresholds, and momentum filters.

---

## Dashboard

The Streamlit dashboard includes three modes:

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

Displays the connected Alpaca paper account:

* Cash
* Equity
* Buying power
* Current positions
* Unrealized P&L
* Open orders

### System Monitoring

Displays:

* Latest market quotes
* Recent signals
* Strategy decisions
* Continuous strategy-cycle status
* Order-status history

---

## Setup

Install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create a `.env` file in the project root:

```env
ALPACA_API_KEY=YOUR_PAPER_API_KEY
ALPACA_SECRET_KEY=YOUR_PAPER_SECRET_KEY
```

Then launch the dashboard:

```bash
python -m streamlit run ui/dashboard.py --server.fileWatcherType none
```

Open:

```text
http://localhost:8501
```

---

## Security and Safety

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

The Alpaca execution client is configured for **paper trading**, and automatic strategy order submission is disabled by default:

```python
submit_orders=False
```

---

## Future Improvements

Potential extensions include:

* WebSocket market-data streaming
* Sharpe ratio and benchmark comparison
* Parameter sensitivity testing
* Walk-forward analysis
* Transaction-cost modeling
* Bracket orders
* Machine-learning signals
* Automated deployment
