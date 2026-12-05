import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone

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
    # 1. MARKET OPEN FILTER (Only block Forex/Gold on Weekends, let BTC run)
    now_utc = datetime.now(timezone.utc)
    is_weekend = now_utc.weekday() in [5, 6]

    for ticker, name in SYMBOLS.items():
        # Skip Forex/Gold on weekends, but keep scanning Bitcoin
        if is_weekend and name in ["GOLD", "EURUSD"]:
            continue

        df_1h = get_data(ticker, "1h", "5d")
        df_15m = get_data(ticker, "15m", "2d")
        
        if df_1h.empty or df_15m.empty or len(df_15m) < 30: continue

        current_price = df_15m['Close'].iloc[-1]
        
        # MARKET STRUCTURE
        sma_20 = df_15m['Close'].rolling(window=20).mean().iloc[-1]
        trend_up = current_price > sma_20
        swing_high = df_15m['High'].iloc[-10:-1].max()
        swing_low = df_15m['Low'].iloc[-10:-1].min()
        bos_up = current_price > swing_high
        bos_down = current_price < swing_low

        # CRT BIAS
        prev_1h_high = df_1h['High'].iloc[-2]
        prev_1h_low = df_1h['Low'].iloc[-2]
        bullish_crt = df_1h['Low'].iloc[-1] < prev_1h_low and df_1h['Close'].iloc[-1] > prev_1h_low
        bearish_crt = df_1h['High'].iloc[-1] > prev_1h_high and df_1h['Close'].iloc[-1] < prev_1h_high

        # ICT ZONES
        bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
        bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]
        bull_ob = df_15m['Close'].iloc[-3] < df_15m['Open'].iloc[-3] and df_15m['Close'].iloc[-1] > df_15m['Open'].iloc[-1]
        bear_ob = df_15m['Close'].iloc[-3] > df_15m['Open'].iloc[-3] and df_15m['Close'].iloc[-1] < df_15m['Open'].iloc[-1]

        # TBS SWEEP & PULLBACK
        tbs_long = df_15m['Low'].iloc[-1] < swing_low and current_price > swing_low
        tbs_short = df_15m['High'].iloc[-1] > swing_high and current_price < swing_high
        pullback_long = trend_up and df_15m['Low'].iloc[-2] < sma_20 and current_price > sma_20
        pullback_short = not trend_up and df_15m['High'].iloc[-2] > sma_20 and current_price < sma_20

        atr = calculate_atr(df_15m)
        sl_buffer = atr * 1.5 

        direction = None
        strategy_detail = ""
        is_late_signal = False
        
        # LONG SETUP
        if (bullish_crt or bos_up or pullback_long) and (tbs_long or bull_fvg or bull_ob):
            direction = "LONG"
            strategy_detail = "Bullish Confluence: "
            if bullish_crt: strategy_detail += "CRT + "
            if bos_up: strategy_detail += "BOS + "
            if tbs_long: strategy_detail += "TBS Sweep + "
            if bull_fvg: strategy_detail += "FVG + "
            if bull_ob: strategy_detail += "Order Block + "
            if pullback_long: strategy_detail += "Pullback Bounce + "
            strategy_detail = strategy_detail.rstrip("+ ")

            entry = current_price
            sl = df_15m['Low'].iloc[-1] - sl_buffer
            
            # LATE SIGNAL CHECK: If the candle is already huge (> 1.5 ATR), it's late!
            candle_size = df_15m['High'].iloc[-1] - df_15m['Low'].iloc[-1]
            if candle_size > (atr * 1.5):
                is_late_signal = True

            risk = entry - sl
            tp1, tp2, tp3 = entry + (risk*1.5), entry + (risk*2.5), entry + (risk*4.0)
            emoji = "🟢"

        # SHORT SETUP
        elif (bearish_crt or bos_down or pullback_short) and (tbs_short or bear_fvg or bear_ob):
            direction = "SHORT"
            strategy_detail = "Bearish Confluence: "
            if bearish_crt: strategy_detail += "CRT + "
            if bos_down: strategy_detail += "BOS + "
            if tbs_short: strategy_detail += "TBS Sweep + "
            if bear_fvg: strategy_detail += "FVG + "
            if bear_ob: strategy_detail += "Order Block + "
            if pullback_short: strategy_detail += "Pullback Bounce + "
            strategy_detail = strategy_detail.rstrip("+ ")

            entry = current_price
            sl = df_15m['High'].iloc[-1] + sl_buffer
            
            # LATE SIGNAL CHECK
            candle_size = df_15m['High'].iloc[-1] - df_15m['Low'].iloc[-1]
            if candle_size > (atr * 1.5):
                is_late_signal = True

            risk = sl - entry
            tp1, tp2, tp3 = entry - (risk*1.5), entry - (risk*2.5), entry - (risk*4.0)
            emoji = "🔴"

        if direction:
            if is_late_signal:
                # The bot detected the setup, but the candle already moved too far
                msg = (
                    f"⚠️ <b>LATE SIGNAL DETECTED: {name} {direction}</b>\n\n"
                    f"🎯 <b>Setup:</b> {strategy_detail}\n"
                    f"🚪 <b>Ideal Entry:</b> {entry:.4f}\n"
                    f"🛑 <b>SL:</b> {sl:.4f}\n\n"
                    f"❌ <i>Price has already moved too fast (Large Candle). DO NOT ENTER NOW. Wait for a pullback to the entry level.</i>"
                )
            else:
                # Perfect signal, fresh setup
                msg = (
                    f"{emoji} <b>{name} {direction} SETUP</b>\n\n"
                    f"🎯 <b>Setup:</b> {strategy_detail}\n"
                    f"🚪 <b>Entry:</b> {entry:.4f}\n"
                    f"🛑 <b>SL:</b> {sl:.4f} <i>(Breathing Room)</i>\n\n"
                    f"💰 <b>TP1:</b> {tp1:.4f}\n"
                    f"💰 <b>TP2:</b> {tp2:.4f}\n"
                    f"💰 <b>TP3:</b> {tp3:.4f}"
                )
            
            send_telegram(msg)
            print(f"Signal Sent: {name} {direction}")

if __name__ == "__main__":
    main()
