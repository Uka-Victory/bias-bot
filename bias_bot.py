import os
import time
import requests
import pandas as pd

# ================= CONFIGURATION =================
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
TWELVE_DATA_KEY = os.environ.get("TWELVE_DATA_KEY")

WATCHLIST = [
    "ETH/USD",
    "GBP/USD",
    "EUR/USD",
    "USD/JPY",
    "USD/CAD",
    "AUD/USD",
    "GBP/JPY",
    "NZD/USD"
]
# =================================================

def send_telegram_alert(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Telegram dispatch error: {e}")

def fetch_closed_candles(symbol, interval, outputsize=40):
    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": symbol,
        "interval": interval,
        "outputsize": outputsize,
        "apikey": TWELVE_DATA_KEY,
        "order": "ASC"
    }
    try:
        res = requests.get(url, params=params, timeout=10).json()
        if "values" not in res:
            return None

        df = pd.DataFrame(res["values"])
        for col in ["open", "high", "low", "close"]:
            df[col] = df[col].astype(float)
        df["datetime"] = pd.to_datetime(df["datetime"])

        # Exclude currently forming candle; retain only closed bars
        return df.iloc[:-1].copy().reset_index(drop=True)
    except Exception as e:
        print(f"API Error fetching {symbol} ({interval}): {e}")
        return None

def find_active_msnr_zones(df, lookback=3):
    """
    Locates structural MSNR support and resistance zones from earlier price structure,
    ignoring recent consolidation bars.
    """
    demands = []
    supplies = []

    # Exclude the 5 most recent candles to prevent price from reacting to itself
    for i in range(lookback, len(df) - 5):
        if df['low'].iloc[i] == min(df['low'].iloc[i-lookback : i+lookback+1]):
            demands.append(max(df['open'].iloc[i], df['close'].iloc[i]))

        if df['high'].iloc[i] == max(df['high'].iloc[i-lookback : i+lookback+1]):
            supplies.append(min(df['open'].iloc[i], df['close'].iloc[i]))

    return {
        "demand": demands[-1] if demands else None,
        "supply": supplies[-1] if supplies else None
    }

def evaluate_contact_rejection(df, zones):
    """
    Isolates the EXACT candle that touched the key level and calculates the breakout 
    trigger strictly from the immediate opposing base/floor prior to that touch.
    """
    if df is None or len(df) < 8:
        return {}

    setups = {}
    demand_level = zones.get("demand")
    supply_level = zones.get("supply")

    # 1. BEARISH REJECTION (Supply/Resistance Touch)
    if supply_level is not None:
        for i in range(len(df) - 1, max(3, len(df) - 6), -1):
            c_touch = df.iloc[i]

            # Verify this specific candle's wick touched/pierced resistance
            if c_touch['high'] >= supply_level * 0.9985 and c_touch['close'] < c_touch['high']:
                # Setup is invalidated if any subsequent candle body closed above this spike
                if any(df.iloc[i:]['close'] > c_touch['high']):
                    continue

                # CRT sweep check: did it sweep the preceding candle's high and close back inside?
                c_prev = df.iloc[i - 1]
                is_crt = (c_touch['high'] > c_prev['high']) and (c_touch['close'] < c_prev['high'])
                label = "CRT + Rejection" if is_crt else "Rejection"

                # LOCAL BASE ANCHOR: Examine the 1-3 bars directly preceding the touch candle.
                # Find the lowest candle body floor (the structural red line) of that launch leg.
                prior_leg = df.iloc[max(0, i - 3) : i]
                trigger = prior_leg[['open', 'close']].min().min()

                setups["BEARISH"] = {
                    "direction": "BEARISH",
                    "label": label,
                    "trigger": trigger,
                    "touch_time": c_touch['datetime']
                }
                break

    # 2. BULLISH REJECTION (Demand/Support Touch)
    if demand_level is not None:
        for i in range(len(df) - 1, max(3, len(df) - 6), -1):
            c_touch = df.iloc[i]

            # Verify this specific candle's wick touched/pierced demand
            if c_touch['low'] <= demand_level * 1.0015 and c_touch['close'] > c_touch['low']:
                # Setup is invalidated if any subsequent candle body closed below this dip
                if any(df.iloc[i:]['close'] < c_touch['low']):
                    continue

                # CRT sweep check: did it sweep the preceding candle's low and close back inside?
                c_prev = df.iloc[i - 1]
                is_crt = (c_touch['low'] < c_prev['low']) and (c_touch['close'] > c_prev['low'])
                label = "CRT + Rejection" if is_crt else "Rejection"

                # LOCAL BASE ANCHOR: Examine the 1-3 bars directly preceding the touch candle.
                # Find the highest candle body ceiling (the structural blue line) of that drop leg.
                prior_leg = df.iloc[max(0, i - 3) : i]
                trigger = prior_leg[['open', 'close']].max().max()

                setups["BULLISH"] = {
                    "direction": "BULLISH",
                    "label": label,
                    "trigger": trigger,
                    "touch_time": c_touch['datetime']
                }
                break

    return setups

def check_breakout_state(ltf_df, trigger_level, direction):
    """
    Checks if a lower timeframe candle body closed past the immediate local origin base.
    """
    if ltf_df is None or len(ltf_df) < 2 or trigger_level is None:
        return "ARMED"

    latest_closed = ltf_df.iloc[-1]
    prev_closed = ltf_df.iloc[-2]

    if direction == "BULLISH":
        if latest_closed['close'] > trigger_level:
            if prev_closed['close'] <= trigger_level:
                return "FRESH_BREAKOUT"
            return "CONFIRMED"
        return "ARMED"

    elif direction == "BEARISH":
        if latest_closed['close'] < trigger_level:
            if prev_closed['close'] >= trigger_level:
                return "FRESH_BREAKOUT"
            return "CONFIRMED"
        return "ARMED"

    return "ARMED"

def evaluate_horizon(htf_df, ltf_df, htf_label, ltf_label):
    zones = find_active_msnr_zones(htf_df) if htf_df is not None else {}
    setups = evaluate_contact_rejection(htf_df, zones)

    if not setups:
        return []

    alerts = []
    for direction, setup in setups.items():
        state = check_breakout_state(ltf_df, setup["trigger"], direction)
        dir_icon = "🟢" if direction == "BULLISH" else "🔴"

        if state == "FRESH_BREAKOUT":
            alerts.append(
                f"⚡ {dir_icon} *{htf_label} {direction.capitalize()} Breakout JUST CONFIRMED!*\n"
                f"└ {ltf_label} body closed past origin base at {setup['trigger']:.5f} ({setup['label']})"
            )
        elif state == "CONFIRMED":
            alerts.append(
                f"{dir_icon} *{htf_label} {direction.capitalize()} Bias Confirmed*\n"
                f"└ Confirmed past origin base at {setup['trigger']:.5f} ({setup['label']})"
            )
        else:
            alerts.append(
                f"🟡 *{htf_label} Bias Armed* ({setup['label']})\n"
                f"└ Watching for {ltf_label} body close past {setup['trigger']:.5f}"
            )

    return alerts

def evaluate_pair(symbol, w1_df, d1_df, h4_df):
    pair_alerts = []

    # Weekly HTF -> Daily LTF Breakout
    weekly = evaluate_horizon(w1_df, d1_df, "Weekly", "Daily")
    pair_alerts.extend(weekly)

    # Daily HTF -> 4H LTF Breakout
    daily = evaluate_horizon(d1_df, h4_df, "Daily", "4H")
    pair_alerts.extend(daily)

    if pair_alerts:
        return f"*{symbol}*\n" + "\n".join(pair_alerts)
    return None

def run_radar():
    print("Executing Market Bias & Breakout Radar...")
    active_alerts = []

    for symbol in WATCHLIST:
        print(f"Scanning {symbol}...")
        w1_df = fetch_closed_candles(symbol, interval="1week", outputsize=35)
        time.sleep(8)
        d1_df = fetch_closed_candles(symbol, interval="1day", outputsize=35)
        time.sleep(8)
        h4_df = fetch_closed_candles(symbol, interval="4h", outputsize=35)
        time.sleep(8)

        result = evaluate_pair(symbol, w1_df, d1_df, h4_df)
        if result:
            active_alerts.append(result)

    # Completely silent if no pairs have an armed setup or confirmed breakout
    if active_alerts:
        message = "🚨 *[MARKET BIAS & BREAKOUT RADAR]*\n\n" + "\n\n".join(active_alerts)
        send_telegram_alert(message)
        print("Telegram alert dispatched.")
    else:
        print("No active setups or fresh breakouts found. Telegram silent.")

if __name__ == "__main__":
    run_radar()