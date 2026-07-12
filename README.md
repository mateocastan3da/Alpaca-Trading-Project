# Alpaca Systematic Trading System

## Overview

This project is a modular systematic trading system built with Python, Alpaca, pandas, Plotly, and Streamlit.

https://drive.google.com/file/d/1yML4lTdwJiebiHBQRI7Tq8mENssmdCoh/view?usp=sharing
Video DEMO ABOVE

The system supports:

- Historical market-data collection
- Continuous quote polling
- Signal generation
- Volatility-based position sizing
- Portfolio risk controls
- Historical backtesting
- Alpaca paper-account monitoring
- Paper-order submission infrastructure
- Order-status monitoring
- A Streamlit dashboard

The system is configured to use Alpaca paper trading only. API credentials are stored securely in a local `.env` file and are excluded from GitHub.

---

## Strategy

The project uses a long-only, momentum-filtered RSI mean-reversion strategy.

The strategy attempts to identify stocks that remain in a broader upward trend but have experienced temporary short-term weakness.

### Entry conditions

A stock generates a buy signal when all of the following conditions are satisfied:

1. The 20-day simple moving average is above the 50-day simple moving average.
2. The closing price is above the 50-day simple moving average.
3. RSI was previously below 40.
4. RSI crosses back above 40.
5. ATR and momentum data are available.
6. The position passes all portfolio risk checks.

The moving-average conditions act as a trend filter. The RSI crossover identifies a possible recovery following a short-term pullback.

### Momentum ranking

If multiple stocks generate buy signals on the same day, the system ranks them using:

```text
Momentum score =
0.50 × 20-day return
+ 0.30 × 60-day return
− 0.20 × 20-day annualized volatility
