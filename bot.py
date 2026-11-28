import os
import requests
import yfinance as yf
import pandas as pd

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message})

def get_data(symbol, interval, period):
    ticker = yf.Ticker(symbol)
    return ticker.history(period=period, interval=interval)

def calculate_rsi(data, window=14):
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    rs = gain / loss
    return (100 - (100 / (1 + rs))).iloc[-1]

def main():
    symbol = "GC=F" # Gold
    
    # 1. FETCH MULTI-TIMEFRAME DATA
    df_4h = get_data(symbol, "1h", "1mo") # Using 1h aggregated for 4H trend proxy
    df_1h = get_data(symbol, "1h", "5d")
    df_15m = get_data(symbol, "15m", "1d")
    
    if df_15m.empty or df_1h.empty:
        print("Data error")
        return

    # 2. MACRO DIRECTION (4H Proxy)
    # Simple trend: price above 20 SMA = Bullish, below = Bearish
    sma_20 = df_4h['Close'].rolling(window=20).mean().iloc[-1]
    current_price = df_15m['Close'].iloc[-1]
    htf_trend = "BULLISH" if current_price > sma_20 else "BEARISH"

    # 3. KEY LEVELS & LIQUIDITY SWEEP (1H)
    recent_high = df_1h['High'].iloc[-10:-1].max() # Previous 10 hours high
    recent_low = df_1h['Low'].iloc[-10:-1].min()   # Previous 10 hours low
    
    sweep_low = df_15m['Low'].iloc[-2] < recent_low and current_price > recent_low
    sweep_high = df_15m['High'].iloc[-2] > recent_high and current_price < recent_high

    # 4. FAIR VALUE GAP (FVG) CHECK (15m)
    # Bullish FVG: Low of current candle > High of 2 candles ago
    # Bearish FVG: High of current candle < Low of 2 candles ago
    bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
    bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]

    rsi = calculate_rsi(df_15m)

    # --- SIGNAL LOGIC ---
    
    # LONG SCENARIO: HTF Bullish + Swept Low + Bullish FVG
    if htf_trend == "BULLISH" and sweep_low and (bull_fvg or rsi < 35):
        sl = df_15m['Low'].iloc[-2] - 2.0 # SL below the sweep
        tp = current_price + ((current_price - sl) * 2) # 1:2 RR
        
        msg = (
            f"🟢 GOLD LONG (SMC Setup)\n"
            f"HTF Trend: {htf_trend}\n"
            f"Trigger: Liquidity Sweep + FVG/RSI\n"
            f"Entry: {current_price:.2f}\n"
            f"SL: {sl:.2f}\n"
            f"TP: {tp:.2f}"
        )
        send_telegram(msg)
        return

    # SHORT SCENARIO: HTF Bearish + Swept High + Bearish FVG
    if htf_trend == "BEARISH" and sweep_high and (bear_fvg or rsi > 65):
        sl = df_15m['High'].iloc[-2] + 2.0 # SL above the sweep
        tp = current_price - ((sl - current_price) * 2)
        
        msg = (
            f"🔴 GOLD SHORT (SMC Setup)\n"
            f"HTF Trend: {htf_trend}\n"
            f"Trigger: Liquidity Sweep + FVG/RSI\n"
            f"Entry: {current_price:.2f}\n"
            f"SL: {sl:.2f}\n"
            f"TP: {tp:.2f}"
        )
        send_telegram(msg)
        return
        
    print(f"No setup. Trend: {htf_trend}, RSI: {rsi:.2f}")

if __name__ == "__main__":
    main()
