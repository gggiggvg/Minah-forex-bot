import os
import requests
import yfinance as yf
import pandas as pd

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message})

def main():
    symbol = "GC=F" # Gold
    ticker = yf.Ticker(symbol)
    
    # Get Weekly and Daily data
    df_w = ticker.history(period="3mo", interval="1wk")
    df_d = ticker.history(period="1mo", interval="1d")
    
    if df_w.empty or df_d.empty:
        return

    current_price = df_d['Close'].iloc[-1]
    
    # Last week's high and low
    last_week_high = df_w['High'].iloc[-2]
    last_week_low = df_w['Low'].iloc[-2]
    
    # Weekly Trend (Price vs 10-Week SMA)
    sma_10 = df_w['Close'].rolling(window=10).mean().iloc[-1]
    weekly_trend = "BULLISH 🟢" if current_price > sma_10 else "BEARISH 🔴"

    # Create the Report
    message = (
        f"📊 **WEEKLY ANALYSIS (Gold)**\n\n"
        f"Current Trend: {weekly_trend}\n"
        f"Current Price: {current_price:.2f}\n\n"
        f"🎯 **Key Levels to Watch:**\n"
        f"Last Week High: {last_week_high:.2f}\n"
        f"Last Week Low: {last_week_low:.2f}\n\n"
        f"💡 **Game Plan:**\n"
        f"If price breaks above {last_week_high:.2f} and holds, look for LONG setups.\n"
        f"If price sweeps below {last_week_low:.2f} and reverses, look for LONG entries (Liquidity Sweep).\n"
        f"If price breaks and closes below {last_week_low:.2f}, look for SHORT setups.\n\n"
        f"Have a great trading week, Mina!"
    )
    send_telegram(message)
    print("Weekly report sent!")

if __name__ == "__main__":
    main()
