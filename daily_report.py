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
    # Market Summary (Dummy data for now, but shows the format)
    market_status = "Range-bound / Choppy"
    
    if not os.path.exists(HISTORY_FILE):
        send_telegram(f"📊 <b>DAILY REPORT</b>\n\nMarket Status: {market_status}\nNo trades were taken today.")
        return

    df = pd.read_csv(HISTORY_FILE)
    if df.empty:
        send_telegram(f"📊 <b>DAILY REPORT</b>\n\nMarket Status: {market_status}\nNo trades were taken today.")
        return

    today = datetime.now().strftime("%Y-%m-%d")
    df['Date'] = pd.to_datetime(df['Date'])
    todays_trades = df[df['Date'].dt.strftime('%Y-%m-%d') == today]

    if todays_trades.empty:
        send_telegram(f"📊 <b>DAILY REPORT</b>\n\nMarket Status: {market_status}\nNo trades were signaled today.")
        return

    total = len(todays_trades)
    wins = len(todays_trades[todays_trades['Status'].str.contains('WIN', na=False)])
    losses = len(todays_trades[todays_trades['Status'].str.contains('LOSS', na=False)])
    win_rate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0

    msg = (
        f"📊 <b>DAILY PERFORMANCE REPORT</b>\n\n"
        f"🌍 <b>Market Status:</b> {market_status}\n"
        f"📈 <b>Total Trades:</b> {total}\n"
        f"✅ <b>Wins:</b> {wins} | ❌ <b>Losses:</b> {losses}\n"
        f"🏆 <b>Win Rate:</b> {win_rate:.1f}%\n\n"
        f"<i>Review your setups and prepare for tomorrow!</i>"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()
