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
    if df.empty:
        send_telegram("📊 <b>DAILY REPORT</b>\n\nNo trades were taken today.")
        return

    today = datetime.now().strftime("%Y-%m-%d")
    df['Date'] = pd.to_datetime(df['Date'])
    todays_trades = df[df['Date'].dt.strftime('%Y-%m-%d') == today]

    if todays_trades.empty:
        send_telegram("📊 <b>DAILY REPORT</b>\n\nNo trades were signaled today.")
        return

    total = len(todays_trades)
    wins = len(todays_trades[todays_trades['Status'] == 'WIN'])
    losses = len(todays_trades[todays_trades['Status'] == 'LOSS'])
    
    # --- STRATEGY AUDIT ENGINE ---
    strategy_stats = ""
    
    # Get unique strategies used today
    for strategy in todays_trades['Strategy'].unique():
        strat_df = todays_trades[todays_trades['Strategy'] == strategy]
        
        s_wins = len(strat_df[strat_df['Status'] == 'WIN'])
        s_losses = len(strat_df[strat_df['Status'] == 'LOSS'])
        
        # Only show strategies that actually finished a trade today
        if s_wins > 0 or s_losses > 0:
            strategy_stats += f"\n🔹 <b>{strategy}:</b>\n   ✅ {s_wins} Wins | ❌ {s_losses} Losses\n"

    if not strategy_stats:
        strategy_stats = "\nNo trades closed today (Trades still open)."

    msg = (
        f"📊 <b>DAILY PERFORMANCE REPORT</b> 📊\n\n"
        f"📈 <b>Total Trades Taken:</b> {total}\n"
        f"✅ <b>Wins:</b> {wins} | ❌ <b>Losses:</b> {losses}\n\n"
        f"🧠 <b>STRATEGY AUDIT:</b>{strategy_stats}\n\n"
        f"<i>Review the losers and consider removing them.</i>"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()
