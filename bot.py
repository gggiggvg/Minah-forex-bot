import os
import requests
import yfinance as yf
import pandas as pd

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

SYMBOLS = {"GC=F": "GOLD", "EURUSD=X": "EURUSD", "BTC-USD": "BITCOIN"}

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"})

def get_data(symbol, interval, period):
    return yf.Ticker(symbol).history(period=period, interval=interval)

def calculate_atr(data, window=14):
    high_low = data['High'] - data['Low']
    high_close = (data['High'] - data['Close'].shift()).abs()
    low_close = (data['Low'] - data['Close'].shift()).abs()
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    true_range = ranges.max(axis=1)
    return true_range.rolling(window=window).mean().iloc[-1]

def main():
    for ticker, name in SYMBOLS.items():
        df_1h = get_data(ticker, "1h", "5d")
        df_15m = get_data(ticker, "15m", "2d")
        
        if df_1h.empty or df_15m.empty or len(df_15m) < 20: continue

        current_price = df_15m['Close'].iloc[-1]
        
        # 1. CRT BIAS (1H)
        prev_1h_high = df_1h['High'].iloc[-2]
        prev_1h_low = df_1h['Low'].iloc[-2]
        bullish_crt = df_1h['Low'].iloc[-1] < prev_1h_low and df_1h['Close'].iloc[-1] > prev_1h_low
        bearish_crt = df_1h['High'].iloc[-1] > prev_1h_high and df_1h['Close'].iloc[-1] < prev_1h_high

        if not bullish_crt and not bearish_crt: continue

        # 2. FVG & ORDER BLOCK CHECK (15m)
        # FVG: Gap between candle 1 and 3. OB: Last opposite candle before a move.
        bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
        bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]
        
        recent_low = df_15m['Low'].iloc[-5:-1].min()
        recent_high = df_15m['High'].iloc[-5:-1].max()
        tbs_long = df_15m['Low'].iloc[-1] < recent_low and current_price > recent_low
        tbs_short = df_15m['High'].iloc[-1] > recent_high and current_price < recent_high

        # 3. DYNAMIC STOP LOSS (ATR)
        atr = calculate_atr(df_15m)
        # Give it 1.5x the ATR for breathing room
        sl_buffer = atr * 1.5 

        direction = None
        strategy_detail = ""

        if bullish_crt and (tbs_long or bull_fvg):
            direction = "LONG"
            strategy_detail = "CRT Bullish + "
            if tbs_long: strategy_detail += "TBS Sweep + "
            if bull_fvg: strategy_detail += "FVG"
            
            entry = current_price
            sl = df_15m['Low'].iloc[-1] - sl_buffer # ATR breathing room
            risk = entry - sl
            tp1 = entry + (risk * 1.5)
            tp2 = entry + (risk * 2.5)
            tp3 = entry + (risk * 4.0)
            emoji = "🟢"

        elif bearish_crt and (tbs_short or bear_fvg):
            direction = "SHORT"
            strategy_detail = "CRT Bearish + "
            if tbs_short: strategy_detail += "TBS Sweep + "
            if bear_fvg: strategy_detail += "FVG"
            
            entry = current_price
            sl = df_15m['High'].iloc[-1] + sl_buffer # ATR breathing room
            risk = sl - entry
            tp1 = entry - (risk * 1.5)
            tp2 = entry - (risk * 2.5)
            tp3 = entry - (risk * 4.0)
            emoji = "🔴"

        if direction:
            msg = (
                f"{emoji} <b>{name} {direction} SETUP</b>\n\n"
                f"🎯 <b>Setup:</b> {strategy_detail}\n"
                f"📊 <b>Bias:</b> {'BULLISH' if bullish_crt else 'BEARISH'} (CRT)\n"
                f"🚪 <b>Entry:</b> {entry:.4f}\n"
                f"🛑 <b>SL:</b> {sl:.4f} <i>(ATR Breathing Room)</i>\n\n"
                f"💰 <b>TP1 (Partial):</b> {tp1:.4f}\n"
                f"💰 <b>TP2 (Main):</b> {tp2:.4f}\n"
                f"💰 <b>TP3 (Runner):</b> {tp3:.4f}\n"
                f"🚀 <i>If momentum is strong, hold for next liquidity pools (TP10+).</i>"
            )
            send_telegram(msg)
            print(f"Signal Sent: {name} {direction}")

if __name__ == "__main__":
    main()
