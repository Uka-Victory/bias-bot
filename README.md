# bias-bot

**bias-bot** is a Python-based market scanner that detects directional bias and breakout confirmations across multiple forex and crypto pairs. It uses multi-timeframe structural analysis to identify high-probability support and resistance zones, then sends real-time alerts to Telegram when a bias is armed or a breakout is confirmed.

The bot runs as a standalone script (`bias_bot.py`) and can be scheduled via GitHub Actions (see `.github/workflows`) to run automatically on a cron schedule.

## Features

- **Multi-Timeframe Bias Detection** – Scans Weekly→Daily and Daily→4H horizons to align higher-timeframe bias with lower-timeframe triggers.
- **MSNR Zone Identification** – Locates structural support (demand) and resistance (supply) zones while excluding recent consolidation bars.
- **CRT & Rejection Pattern Recognition** – Detects candle-range-theory (CRT) sweeps and rejection wicks at key levels, labeling setups as `CRT + Rejection` or `Rejection`.
- **Breakout State Tracking** – Monitors whether a setup is `ARMED`, `FRESH_BREAKOUT`, or `CONFIRMED` based on closed candle bodies past the trigger level.
- **Telegram Alert Integration** – Pushes formatted Markdown alerts directly to a Telegram chat when a valid setup is detected.
- **Silent Mode** – Sends no message when no pairs have an active setup, reducing alert noise.
- **Configurable Watchlist** – Tracks a predefined list of pairs (ETH/USD, GBP/USD, EUR/USD, USD/JPY, USD/CAD, AUD/USD, GBP/JPY, NZD/USD) that can be modified in the script.

## How It Works

1. **Data Fetching** – Pulls closed candles from the Twelve Data API at Weekly, Daily, and 4H intervals for each pair in the watchlist.
2. **Zone Extraction** – Identifies recent structural supply and demand zones using a lookback window that avoids reacting to the most recent price action.
3. **Setup Evaluation** – Checks for wick-based rejections or CRT sweeps at those zones and calculates a trigger level from the origin base preceding the touch.
4. **Breakout Confirmation** – Compares the latest closed lower-timeframe candle against the trigger to classify the setup as armed, freshly broken out, or confirmed.
5. **Alert Dispatch** – Aggregates all active setups into a single Telegram message and sends it via the Bot API.

## Prerequisites

- Python 3.8+
- A [Twelve Data](https://twelvedata.com/) API key (for market data)
- A Telegram bot token and chat ID (for alerts)

## Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/Uka-Victory/bias-bot.git
   cd bias-bot
   
