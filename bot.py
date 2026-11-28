import os
import requests
import yfinance as yf
import pandas as pd

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    # Added parse_mode HTML to fix the bold text issue
    requests.post(url, json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"})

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
    df_4h = get_data(symbol, "1h", "1mo")
    df_1h = get_data(symbol, "1h", "5d")
    df_15m = get_data(symbol, "15m", "1d")
    
    if df_15m.empty or df_1h.empty:
        return

    # Macro Trend
    sma_20 = df_4h['Close'].rolling(window=20).mean().iloc[-1]
    current_price = df_15m['Close'].iloc[-1]
    htf_trend = "BULLISH" if current_price > sma_20 else "BEARISH"

    # Key Levels & Sweeps
    recent_high = df_1h['High'].iloc[-10:-1].max()
    recent_low = df_1h['Low'].iloc[-10:-1].min()
    sweep_low = df_15m['Low'].iloc[-2] < recent_low and current_price > recent_low
    sweep_high = df_15m['High'].iloc[-2] > recent_high and current_price < recent_high

    # FVG Check
    bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
    bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]
    rsi = calculate_rsi(df_15m)

    # --- LONG SCENARIO ---
    if htf_trend == "BULLISH" and sweep_low and (bull_fvg or rsi < 35):
        strategy_used = "ICT Liquidity Sweep + Bullish FVG" if bull_fvg else "SMC Sweep + RSI Oversold"
        
        sl = df_15m['Low'].iloc[-2] - 2.0
        risk = current_price - sl
        
        tp1 = current_price + (risk * 1.5) # 1.5 Risk
        tp2 = current_price + (risk * 2.5) # 2.5 Risk
        tp3 = current_price + (risk * 4.0) # 4.0 Risk (Swing target)
        
        msg = (
            f"🟢 <b>GOLD LONG SETUP</b>\n\n"
            f"🎯 <b>Strategy:</b> {strategy_used}\n"
            f"📈 <b>HTF Trend:</b> {htf_trend}\n\n"
            f"🚪 <b>Entry:</b> {current_price:.2f}\n"
            f"🛑 <b>SL:</b> {sl:.2f}\n\n"
            f"💰 <b>TP1 (Partial):</b> {tp1:.2f}\n"
            f"💰 <b>TP2 (Main):</b> {tp2:.2f}\n"
            f"💰 <b>TP3 (Runner):</b> {tp3:.2f}"
        )
        send_telegram(msg)
        return

    # --- SHORT SCENARIO ---
    if htf_trend == "BEARISH" and sweep_high and (bear_fvg or rsi > 65):
        strategy_used = "ICT Liquidity Sweep + Bearish FVG" if bear_fvg else "SMC Sweep + RSI Overbought"
        
        sl = df_15m['High'].iloc[-2] + 2.0
        risk = sl - current_price
        
        tp1 = current_price - (risk * 1.5)
        tp2 = current_price - (risk * 2.5)
        tp3 = current_price - (risk * 4.0)
        
        msg = (
            f"🔴 <b>GOLD SHORT SETUP</b>\n\n"
            f"🎯 <b>Strategy:</b> {strategy_used}\n"
            f"📉 <b>HTF Trend:</b> {htf_trend}\n\n"
            f"🚪 <b>Entry:</b> {current_price:.2f}\n"
            f"🛑 <b>SL:</b> {sl:.2f}\n\n"
            f"💰 <b>TP1 (Partial):</b> {tp1:.2f}\n"
            f"💰 <b>TP2 (Main):</b> {tp2:.2f}\n"
            f"💰 <b>TP3 (Runner):</b> {tp3:.2f}"
        )
        send_telegram(msg)
        return
        
    print("No setup.")

if __name__ == "__main__":
    main()
