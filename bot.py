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
        if signal_sent_recently(pair_name): continue

        df_4h = get_data(ticker_symbol, "1h", "1mo")
        df_15m = get_data(ticker_symbol, "15m", "5d")
        
        if df_15m.empty or len(df_15m) < 20: continue

        current_price = df_15m['Close'].iloc[-1]
        sma_20 = df_4h['Close'].rolling(window=20).mean().iloc[-1]
        htf_trend = "BULLISH" if current_price > sma_20 else "BEARISH"
        rsi = calculate_rsi(df_15m)

        # --- NEW STRATEGY: TREND CONTINUATION PULLBACK ---
        # Look for a red candle followed by a strong green candle that closes above the previous high
        prev_candle_bearish = df_15m['Close'].iloc[-2] < df_15m['Open'].iloc[-2]
        current_candle_bullish = df_15m['Close'].iloc[-1] > df_15m['Open'].iloc[-1]
        engulfing = df_15m['Close'].iloc[-1] > df_15m['High'].iloc[-2]
        
        # RSI Pullback (RSI dips below 50 then crosses back up)
        rsi_crossed_up = (calculate_rsi(df_15m.iloc[:-1]) < 50) and (rsi > 50)
        
        pullback_long = htf_trend == "BULLISH" and prev_candle_bearish and current_candle_bullish and engulfing and rsi_crossed_up

        # For shorts (opposite)
        prev_candle_bullish = df_15m['Close'].iloc[-2] > df_15m['Open'].iloc[-2]
        current_candle_bearish = df_15m['Close'].iloc[-1] < df_15m['Open'].iloc[-1]
        engulfing_down = df_15m['Close'].iloc[-1] < df_15m['Low'].iloc[-2]
        rsi_crossed_down = (calculate_rsi(df_15m.iloc[:-1]) > 50) and (rsi < 50)
        
        pullback_short = htf_trend == "BEARISH" and prev_candle_bullish and current_candle_bearish and engulfing_down and rsi_crossed_down

        strategy_triggered = None
        direction = None

        if pullback_long:
            strategy_triggered = "Trend Continuation (Pullback)"
            direction = "LONG"
        elif pullback_short:
            strategy_triggered = "Trend Continuation (Pullback)"
            direction = "SHORT"

        if strategy_triggered and direction:
            entry = current_price
            if pair_name == "BITCOIN": sl_distance = 200.0 
            elif pair_name == "GOLD": sl_distance = 3.0 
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
