import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone, timedelta

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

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

# --- TRADE TRACKER ---
def check_open_trades(current_price):
    if not os.path.exists(HISTORY_FILE): return
        
    df = pd.read_csv(HISTORY_FILE)
    if df.empty: return

    # Find trades that are still OPEN
    open_trades = df[df['Status'] == 'OPEN']
    for index, trade in open_trades.iterrows():
        result = None
        
        # Check Longs
        if trade['Direction'] == 'LONG':
            if current_price <= trade['SL']: result = 'LOSS (Hit SL)'
            elif current_price >= trade['TP3']: result = 'WIN (Hit TP3)'
            elif current_price >= trade['TP2']: result = 'WIN (Hit TP2)'
            elif current_price >= trade['TP1']: result = 'WIN (Hit TP1)'
        # Check Shorts
        elif trade['Direction'] == 'SHORT':
            if current_price >= trade['SL']: result = 'LOSS (Hit SL)'
            elif current_price <= trade['TP3']: result = 'WIN (Hit TP3)'
            elif current_price <= trade['TP2']: result = 'WIN (Hit TP2)'
            elif current_price <= trade['TP1']: result = 'WIN (Hit TP1)'

        # If it hit SL or TP, notify and update
        if result:
            df.at[index, 'Status'] = result
            msg = f"🔔 <b>TRADE CLOSED</b>\n\n{trade['Direction']} from {trade['Entry']:.2f}\nResult: <b>{result}</b>"
            send_telegram(msg)
        else:
            # Check for Invalidated Trades (older than 12 hours without hitting TP1)
            trade_time = pd.to_datetime(trade['Date'])
            now = pd.Timestamp.now()
            hours_open = (now - trade_time).total_seconds() / 3600.0
            
            if hours_open > 12: # If 12 hours pass, cancel the trade
                df.at[index, 'Status'] = 'INVALIDATED'
                msg = f"⚠️ <b>TRADE INVALIDATED</b>\n\n{trade['Direction']} from {trade['Entry']:.2f} took too long to move. Setup is dead."
                send_telegram(msg)

    df.to_csv(HISTORY_FILE, index=False)

def log_new_trade(direction, strategy, entry, sl, tp1, tp2, tp3):
    new_trade = pd.DataFrame([{
        'Date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 'Direction': direction, 'Strategy': strategy,
        'Entry': entry, 'SL': sl, 'TP1': tp1, 'TP2': tp2, 'TP3': tp3, 'Status': 'OPEN'
    }])
    if os.path.exists(HISTORY_FILE):
        new_trade.to_csv(HISTORY_FILE, mode='a', header=False, index=False)
    else:
        new_trade.to_csv(HISTORY_FILE, index=False)

# --- MAIN BOT ---
def main():
    symbol = "GC=F"
    df_4h = get_data(symbol, "1h", "1mo")
    df_1h = get_data(symbol, "1h", "5d")
    df_15m = get_data(symbol, "15m", "1d")
    
    if df_15m.empty or df_1h.empty: return

    current_price = df_15m['Close'].iloc[-1]
    
    # 1. Update existing trades first
    check_open_trades(current_price)

    # 2. Check for new setups (Simplified SMC + ICT logic)
    sma_20 = df_4h['Close'].rolling(window=20).mean().iloc[-1]
    htf_trend = "BULLISH" if current_price > sma_20 else "BEARISH"
    
    recent_high = df_1h['High'].iloc[-10:-1].max()
    recent_low = df_1h['Low'].iloc[-10:-1].min()
    sweep_low = df_15m['Low'].iloc[-2] < recent_low and current_price > recent_low
    sweep_high = df_15m['High'].iloc[-2] > recent_high and current_price < recent_high
    bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
    bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]

    strategy_triggered = None
    direction = None

    if htf_trend == "BULLISH" and sweep_low and bull_fvg:
        strategy_triggered = "SMC Liquidity Sweep + FVG"
        direction = "LONG"
    elif htf_trend == "BEARISH" and sweep_high and bear_fvg:
        strategy_triggered = "SMC Liquidity Sweep + FVG"
        direction = "SHORT"

    if strategy_triggered and direction:
        entry = current_price
        if direction == "LONG":
            sl = df_15m['Low'].iloc[-3:].min() - 1.5
            risk = entry - sl
            tp1, tp2, tp3 = entry + (risk*1.5), entry + (risk*2.5), entry + (risk*4.0)
            emoji = "🟢"
        else:
            sl = df_15m['High'].iloc[-3:].max() + 1.5
            risk = sl - entry
            tp1, tp2, tp3 = entry - (risk*1.5), entry - (risk*2.5), entry - (risk*4.0)
            emoji = "🔴"

        log_new_trade(direction, strategy_triggered, entry, sl, tp1, tp2, tp3)

        msg = (
            f"{emoji} <b>NEW {direction} SETUP</b>\n\n"
            f"🎯 <b>Strategy:</b> {strategy_triggered}\n"
            f"🚪 <b>Entry:</b> {entry:.2f} | 🛑 <b>SL:</b> {sl:.2f}\n"
            f"💰 <b>TP1:</b> {tp1:.2f} | <b>TP2:</b> {tp2:.2f} | <b>TP3:</b> {tp3:.2f}"
        )
        send_telegram(msg)

if __name__ == "__main__":
    main()
