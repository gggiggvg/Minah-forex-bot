import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone, timedelta

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

# --- ADD YOUR PAIRS HERE ---
# GC=F (Gold), EURUSD=X (Euro), BTC-USD (Bitcoin)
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

# --- TRADE TRACKER ---
def check_open_trades(current_prices):
    if not os.path.exists(HISTORY_FILE): return
        
    df = pd.read_csv(HISTORY_FILE)
    if df.empty: return

    open_trades = df[df['Status'] == 'OPEN']
    for index, trade in open_trades.iterrows():
        # Only check if we have a price for this specific symbol
        if trade['Pair'] not in current_prices:
            continue
            
        current_price = current_prices[trade['Pair']]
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

        if result:
            df.at[index, 'Status'] = result
            msg = f"🔔 <b>TRADE CLOSED</b>\n\n{trade['Pair']} {trade['Direction']} from {trade['Entry']:.4f}\nResult: <b>{result}</b>"
            send_telegram(msg)
        else:
            # Check for Invalidated Trades (older than 12 hours)
            trade_time = pd.to_datetime(trade['Date'])
            now = pd.Timestamp.now()
            hours_open = (now - trade_time).total_seconds() / 3600.0
            
            if hours_open > 12:
                df.at[index, 'Status'] = 'INVALIDATED'
                msg = f"⚠️ <b>TRADE INVALIDATED</b>\n\n{trade['Pair']} {trade['Direction']} took too long to move. Setup is dead."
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

# --- MAIN BOT ---
def main():
    current_prices = {}
    
    # 1. Fetch current prices for all symbols first to track open trades
    for ticker_symbol in SYMBOLS.keys():
        df = get_data(ticker_symbol, "15m", "1d")
        if not df.empty:
            current_prices[ticker_symbol] = df['Close'].iloc[-1]
            
    # 2. Update existing trades
    if current_prices:
        check_open_trades(current_prices)

    # 3. Scan for new setups
    for ticker_symbol, pair_name in SYMBOLS.items():
        df_4h = get_data(ticker_symbol, "1h", "1mo")
        df_1h = get_data(ticker_symbol, "1h", "5d")
        df_15m = get_data(ticker_symbol, "15m", "1d")
        
        if df_15m.empty or df_1h.empty:
            continue

        current_price = df_15m['Close'].iloc[-1]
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
            
            # Adjust Stop Loss distance based on the asset's price (Bitcoin needs a wider SL than Euro)
            if pair_name == "BITCOIN":
                sl_distance = 200.0 
            elif pair_name == "GOLD":
                sl_distance = 2.0
            else:
                sl_distance = 0.0020 # For EURUSD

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
            print(f"Signal Sent: {pair_name}")

if __name__ == "__main__":
    main()
