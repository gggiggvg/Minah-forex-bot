import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone, timedelta

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

SYMBOLS = {
    "GC=F": "GOLD",
    "EURUSD=X": "EURUSD",
    "BTC-USD": "BITCOIN"
}

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"})

def get_data(symbol, interval, period):
    return yf.Ticker(symbol).history(period=period, interval=interval)

def calculate_rsi(data, window=14):
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    return (100 - (100 / (1 + (gain / loss)))).iloc[-1]

def check_open_trades(current_prices):
    if not os.path.exists(HISTORY_FILE): return
    df = pd.read_csv(HISTORY_FILE)
    if df.empty: return

    open_trades = df[df['Status'] == 'OPEN']
    for index, trade in open_trades.iterrows():
        if trade['Pair'] not in current_prices: continue
        current_price = current_prices[trade['Pair']]
        result = None
        
        if trade['Direction'] == 'LONG':
            if current_price <= trade['SL']: result = 'LOSS (Hit SL)'
            elif current_price >= trade['TP3']: result = 'WIN (Hit TP3)'
            elif current_price >= trade['TP2']: result = 'WIN (Hit TP2)'
            elif current_price >= trade['TP1']: result = 'WIN (Hit TP1)'
        elif trade['Direction'] == 'SHORT':
            if current_price >= trade['SL']: result = 'LOSS (Hit SL)'
            elif current_price <= trade['TP3']: result = 'WIN (Hit TP3)'
            elif current_price <= trade['TP2']: result = 'WIN (Hit TP2)'
            elif current_price <= trade['TP1']: result = 'WIN (Hit TP1)'

        if result:
            df.at[index, 'Status'] = result
            msg = f"🔔 <b>TRADE CLOSED</b>\n\n{trade['Pair']} {trade['Direction']}\nResult: <b>{result}</b>"
            send_telegram(msg)

    df.to_csv(HISTORY_FILE, index=False)

def log_new_trade(pair, direction, strategy, entry, sl, tp1, tp2, tp3):
    new_trade = pd.DataFrame([{
        'Date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 'Pair': pair, 'Direction': direction, 'Strategy': strategy,
        'Entry': entry, 'SL': sl, 'TP1': tp1, 'TP2': tp2, 'TP3': tp3, 'Status': 'OPEN'
    }])
    if os.path.exists(HISTORY_FILE):
        new_trade.to_csv(HISTORY_FILE, mode='a', header=False, index=False)
    else:
        new_trade.to_csv(HISTORY_FILE, index=False)

# Check if we already sent a signal for this pair in the last 60 minutes
def signal_sent_recently(pair_name):
    if not os.path.exists(HISTORY_FILE): return False
    df = pd.read_csv(HISTORY_FILE)
    if df.empty: return False
    df['Date'] = pd.to_datetime(df['Date'])
    recent = df[(df['Pair'] == pair_name) & (df['Date'] > (pd.Timestamp.now() - pd.Timedelta(hours=1)))]
    return not recent.empty

def main():
    current_prices = {}
    for ticker_symbol in SYMBOLS.keys():
        df = get_data(ticker_symbol, "15m", "1d")
        if not df.empty:
            current_prices[ticker_symbol] = df['Close'].iloc[-1]
            
    if current_prices:
        check_open_trades(current_prices)

    for ticker_symbol, pair_name in SYMBOLS.items():
        # Don't spam the same pair
        if signal_sent_recently(pair_name):
            continue

        df_4h = get_data(ticker_symbol, "1h", "1mo")
        df_1h = get_data(ticker_symbol, "1h", "5d")
        df_15m = get_data(ticker_symbol, "15m", "5d")
        
        if df_15m.empty or df_1h.empty or len(df_15m) < 20: continue

        current_price = df_15m['Close'].iloc[-1]
        sma_20 = df_4h['Close'].rolling(window=20).mean().iloc[-1]
        htf_trend = "BULLISH" if current_price > sma_20 else "BEARISH"
        rsi = calculate_rsi(df_15m)
        
        # --- 1. SMC LIQUIDITY SWEEP + FVG ---
        recent_high_1h = df_1h['High'].iloc[-10:-1].max()
        recent_low_1h = df_1h['Low'].iloc[-10:-1].min()
        sweep_low = df_15m['Low'].iloc[-2] < recent_low_1h and current_price > recent_low_1h
        sweep_high = df_15m['High'].iloc[-2] > recent_high_1h and current_price < recent_high_1h
        bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
        bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]

        smc_long = htf_trend == "BULLISH" and sweep_low and bull_fvg
        smc_short = htf_trend == "BEARISH" and sweep_high and bear_fvg

        # --- 2. ICT ORDER BLOCK (15m) ---
        is_bull_ob = (df_15m['Close'].iloc[-1] > df_15m['Open'].iloc[-1]) and (df_15m['Close'].iloc[-3] < df_15m['Open'].iloc[-3])
        is_bear_ob = (df_15m['Close'].iloc[-1] < df_15m['Open'].iloc[-1]) and (df_15m['Close'].iloc[-3] > df_15m['Open'].iloc[-3])
        
        ict_long = htf_trend == "BULLISH" and is_bull_ob and rsi < 45
        ict_short = htf_trend == "BEARISH" and is_bear_ob and rsi > 55

        # --- 3. RSI DIVERGENCE ---
        # Simple divergence: Price made a lower low, RSI made a higher low (or vice versa)
        bull_div = (df_15m['Close'].iloc[-1] < df_15m['Close'].iloc[-5]) and (rsi > calculate_rsi(df_15m.iloc[:-2])) and (rsi < 40)
        bear_div = (df_15m['Close'].iloc[-1] > df_15m['Close'].iloc[-5]) and (rsi < calculate_rsi(df_15m.iloc[:-2])) and (rsi > 60)

        rsi_long = htf_trend == "BULLISH" and bull_div
        rsi_short = htf_trend == "BEARISH" and bear_div

        strategy_triggered = None
        direction = None

        # Priority execution
        if smc_long or ict_long or rsi_long:
            direction = "LONG"
            if smc_long: strategy_triggered = "SMC Liquidity Sweep + FVG"
            elif ict_long: strategy_triggered = "ICT Order Block + RSI"
            else: strategy_triggered = "RSI Bullish Divergence"
            
        elif smc_short or ict_short or rsi_short:
            direction = "SHORT"
            if smc_short: strategy_triggered = "SMC Liquidity Sweep + FVG"
            elif ict_short: strategy_triggered = "ICT Order Block + RSI"
            else: strategy_triggered = "RSI Bearish Divergence"

        if strategy_triggered and direction:
            entry = current_price
            if pair_name == "BITCOIN": sl_distance = 200.0 
            elif pair_name == "GOLD": sl_distance = 3.0 # Widened slightly for Gold
            else: sl_distance = 0.0020

            if direction == "LONG":
                sl = entry - sl_distance
                risk = entry - sl
                tp1, tp2, tp3 = entry + (risk*1.5), entry + (risk*2.5), entry + (risk*4.0)
                emoji = "🟢"
            else:
                sl = entry + sl_distance
                risk = sl - entry
                tp1, tp2, tp3 = entry - (risk*1.5), entry - (risk*2.5), entry - (risk*4.0)
                emoji = "🔴"

            log_new_trade(pair_name, direction, strategy_triggered, entry, sl, tp1, tp2, tp3)

            msg = (
                f"{emoji} <b>{pair_name} {direction} SETUP</b>\n\n"
                f"🎯 <b>Strategy:</b> {strategy_triggered}\n"
                f"🚪 <b>Entry:</b> {entry:.4f} | 🛑 <b>SL:</b> {sl:.4f}\n"
                f"💰 <b>TP1:</b> {tp1:.4f} | <b>TP2:</b> {tp2:.4f} | <b>TP3:</b> {tp3:.4f}"
            )
            send_telegram(msg)
            print(f"Signal Sent: {pair_name} via {strategy_triggered}")

if __name__ == "__main__":
    main()
