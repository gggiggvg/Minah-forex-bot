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
    open_trades = len(todays_trades[todays_trades['Status'] == 'OPEN'])
    
    # Only count closed trades for the win rate
    closed_trades = todays_trades[todays_trades['Status'].isin(['WIN', 'LOSS', 'TP1_HIT', 'TP2_HIT', 'TIMEOUT'])]
    wins = len(closed_trades[closed_trades['Status'].isin(['WIN', 'TP1_HIT', 'TP2_HIT'])])
    losses = len(closed_trades[closed_trades['Status'].isin(['LOSS', 'TIMEOUT'])])
    
    win_rate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0

    # Simplify the strategy names so it's not a massive list
    strategy_stats = ""
    if not closed_trades.empty:
        for strategy in closed_trades['Strategy'].unique():
            strat_df = closed_trades[closed_trades['Strategy'] == strategy]
            s_wins = len(strat_df[strat_df['Status'].isin(['WIN', 'TP1_HIT', 'TP2_HIT'])])
            s_losses = len(strat_df[strat_df['Status'].isin(['LOSS', 'TIMEOUT'])])
            
            # Shorten the strategy name for the report
            short_name = strategy.replace("Bullish Confluence: ", "🟢 ").replace("Bearish Confluence: ", "🔴 ")
            strategy_stats += f"\n🔹 <b>{short_name}</b>\n   ✅ {s_wins} W | ❌ {s_losses} L\n"

    if not strategy_stats:
        strategy_stats = "\nWaiting for trades to close..."

    msg = (
        f"📊 <b>DAILY PERFORMANCE REPORT</b> 📊\n\n"
        f"📈 <b>Total Trades:</b> {total}\n"
        f"⏳ <b>Still Open:</b> {open_trades}\n"
        f"✅ <b>Wins:</b> {wins} | ❌ <b>Losses:</b> {losses}\n"
        f"🏆 <b>Win Rate (Closed):</b> {win_rate:.1f}%\n\n"
        f"🧠 <b>STRATEGY AUDIT:</b>{strategy_stats}\n"
        f"<i>Review the losers and consider removing them.</i>"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()
