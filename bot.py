import os
import requests
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"})

def get_data(symbol, interval, period):
    ticker = yf.Ticker(symbol)
    return ticker.history(period=period, interval=interval)

def calculate_rsi(data, window=14):
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def main():
    symbol = "GC=F"
    df_4h = get_data(symbol, "1h", "1mo")
    df_1h = get_data(symbol, "1h", "5d")
    df_15m = get_data(symbol, "15m", "1d")
    
    if df_15m.empty or df_1h.empty:
        return

    # --- TIME SETUP (Nigeria is UTC+1) ---
    now_utc = datetime.now(timezone.utc)
    now_wat = now_utc + timedelta(hours=1)
    current_hour = now_wat.hour

    # --- CORE DATA ---
    sma_20 = df_4h['Close'].rolling(window=20).mean().iloc[-1]
    current_price = df_15m['Close'].iloc[-1]
    htf_trend = "BULLISH" if current_price > sma_20 else "BEARISH"
    
    rsi_series = calculate_rsi(df_15m)
    rsi = rsi_series.iloc[-1]

    # --- 1. SUPPORT & RESISTANCE (S&R) ---
    # Looks at the last 50 hours for major pivots
    res_level = df_1h['High'].rolling(window=50).max().iloc[-1]
    sup_level = df_1h['Low'].rolling(window=50).min().iloc[-1]
    
    # Is price near Support (for longs) or Resistance (for shorts)?
    near_support = current_price <= (sup_level * 1.005)
    near_resistance = current_price >= (res_level * 0.995)

    # --- 2. ICT ORDER BLOCKS (OB) ---
    # Bullish OB: Last down candle before a strong up move (simplified)
    is_bull_ob = (df_15m['Close'].iloc[-1] > df_15m['High'].iloc[-4]) and (df_15m['Close'].iloc[-4] < df_15m['Open'].iloc[-4])
    # Bearish OB: Last up candle before a strong down move
    is_bear_ob = (df_15m['Close'].iloc[-1] < df_15m['Low'].iloc[-4]) and (df_15m['Close'].iloc[-4] > df_15m['Open'].iloc[-4])

    # --- 3. GAP FILLS (GF) ---
    # Check if there is a gap between yesterday's close and today's open on the 1H chart
    prev_close = df_1h['Close'].iloc[-2]
    current_open = df_1h['Open'].iloc[-1]
    gap_up = current_open > prev_close
    gap_down = current_open < prev_close
    filling_gap_up = gap_up and (current_price < current_open) and (current_price > prev_close)
    filling_gap_down = gap_down and (current_price > current_open) and (current_price < prev_close)

    # --- 4. TRENDLINES (Simplified Breakout) ---
    # If price breaks the high of the last 10 candles, it's a bullish trendline break
    bull_tl_break = current_price > df_15m['High'].iloc[-10:-1].max()
    bear_tl_break = current_price < df_15m['Low'].iloc[-10:-1].min()

    # --- 5. LIQUIDITY SWEEPS & FVG (SMC) ---
    recent_high = df_1h['High'].iloc[-10:-1].max()
    recent_low = df_1h['Low'].iloc[-10:-1].min()
    sweep_low = df_15m['Low'].iloc[-2] < recent_low and current_price > recent_low
    sweep_high = df_15m['High'].iloc[-2] > recent_high and current_price < recent_high
    bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
    bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]

    # --- ICT SILVER BULLET TIME ---
    is_silver_bullet_time = 14 <= current_hour <= 17

    # ==========================================
    #           STRATEGY EXECUTION
    # ==========================================
    strategy_triggered = None
    direction = None

    # --- LONGS ---
    if htf_trend == "BULLISH":
        if (sweep_low and bull_fvg) or (near_support and is_bull_ob):
            strategy_triggered = "SMC Sweep / ICT Order Block (at Support)"
            direction = "LONG"
        elif is_silver_bullet_time and bull_fvg:
            strategy_triggered = "ICT Silver Bullet (NY Session)"
            direction = "LONG"
        elif filling_gap_up or (near_support and bull_tl_break):
            strategy_triggered = "Gap Fill / Trendline Break"
            direction = "LONG"

    # --- SHORTS ---
    elif htf_trend == "BEARISH":
        if (sweep_high and bear_fvg) or (near_resistance and is_bear_ob):
            strategy_triggered = "SMC Sweep / ICT Order Block (at Resistance)"
            direction = "SHORT"
        elif is_silver_bullet_time and bear_fvg:
            strategy_triggered = "ICT Silver Bullet (NY Session)"
            direction = "SHORT"
        elif filling_gap_down or (near_resistance and bear_tl_break):
            strategy_triggered = "Gap Fill / Trendline Break"
            direction = "SHORT"

    # --- EXECUTE SIGNAL ---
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

        msg = (
            f"{emoji} <b>GOLD {direction} SETUP</b>\n\n"
            f"🎯 <b>Strategy:</b> {strategy_triggered}\n"
            f"📊 <b>HTF Trend:</b> {htf_trend}\n\n"
            f"🚪 <b>Entry:</b> {entry:.2f}\n"
            f"🛑 <b>SL:</b> {sl:.2f}\n\n"
            f"💰 <b>TP1:</b> {tp1:.2f}\n"
            f"💰 <b>TP2:</b> {tp2:.2f}\n"
            f"💰 <b>TP3:</b> {tp3:.2f}"
        )
        send_telegram(msg)
        print(f"Signal Sent: {strategy_triggered}")
    else:
        print("No high-probability setups right now.")

if __name__ == "__main__":
    main()
