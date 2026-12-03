import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"})

def main():
    # 1. WEEKLY MARKET BIAS
    ticker = yf.Ticker("GC=F")
    df_w = ticker.history(period="3mo", interval="1wk")
    current_price = df_w['Close'].iloc[-1]
    last_week_high = df_w['High'].iloc[-2]
    last_week_low = df_w['Low'].iloc[-2]
    sma_10 = df_w['Close'].rolling(window=10).mean().iloc[-1]
    weekly_trend = "BULLISH 🟢" if current_price > sma_10 else "BEARISH 🔴"

    # 2. WEEKLY STRATEGY PERFORMANCE
    strategy_stats = "No trades logged this week."
    if os.path.exists(HISTORY_FILE):
        df = pd.read_csv(HISTORY_FILE)
        if not df.empty:
            df['Date'] = pd.to_datetime(df['Date'])
            # Filter last 7 days
            past_week = df[df['Date'] > (datetime.now() - timedelta(days=7))]
            
            if not past_week.empty:
                strategy_stats = ""
                for strategy in past_week['Strategy'].unique():
                    strat_df = past_week[past_week['Strategy'] == strategy]
                    s_wins = len(strat_df[strat_df['Status'].str.contains('WIN', na=False)])
                    s_losses = len(strat_df[strat_df['Status'].str.contains('LOSS', na=False)])
                    strat_df['Strategy']
                    strategy_stats += f"🔹 {strategy}: {s_wins} Wins, {s_losses} Losses\n"

    msg = (
        f"📊 <b>WEEKEND BRIEFING</b>\n\n"
        f"<b>1. MARKET OUTLOOK (Gold):</b>\n"
        f"Trend: {weekly_trend}\n"
        f"Current: {current_price:.2f}\n"
        f"Key High: {last_week_high:.2f} | Key Low: {last_week_low:.2f}\n\n"
        f"<b>2. WEEKLY STRATEGY WIN RATE:</b>\n"
        f"{strategy_stats}\n"
        f"<i>Prepare for the new week, Mina!</i>"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()
