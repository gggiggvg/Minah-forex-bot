import os
import requests
import pandas as pd
from datetime import datetime

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"})

def main():
    if not os.path.exists(HISTORY_FILE):
        send_telegram("📊 <b>DAILY REPORT</b>\n\nNo trades were taken today.")
        return

    df = pd.read_csv(HISTORY_FILE)
    today = datetime.now().strftime("%Y-%m-%d")
    df['Date'] = pd.to_datetime(df['Date'])
    todays_trades = df[df['Date'].dt.strftime('%Y-%m-%d') == today]

    if todays_trades.empty:
        send_telegram("📊 <b>DAILY REPORT</b>\n\nNo trades were signaled today.")
        return

    # Overall Stats
    total = len(todays_trades)
    wins = len(todays_trades[todays_trades['Status'].str.contains('WIN', na=False)])
    losses = len(todays_trades[todays_trades['Status'].str.contains('LOSS', na=False)])
    
    # Strategy Breakdown
    strategy_stats = ""
    for strategy in todays_trades['Strategy'].unique():
        strat_df = todays_trades[todays_trades['Strategy'] == strategy]
        s_wins = len(strat_df[strat_df['Status'].str.contains('WIN', na=False)])
        s_losses = len(strat_df[strat_df['Status'].str.contains('LOSS', na=False)])
        strategy_stats += f"🔹 {strategy}: {s_wins} Wins, {s_losses} Losses\n"

    msg = (
        f"📊 <b>DAILY PERFORMANCE REPORT</b> 📊\n\n"
        f"Total Signals: <b>{total}</b>\n"
        f"✅ Wins: {wins} | ❌ Losses: {losses}\n\n"
        f"🧠 <b>Strategy Breakdown:</b>\n{strategy_stats}\n"
        f"<i>Keep up the great work, Mina!</i>"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()
