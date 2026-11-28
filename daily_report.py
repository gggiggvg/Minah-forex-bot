import os
import requests
import yfinance as yf

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"})

def main():
    symbol = "GC=F"
    ticker = yf.Ticker(symbol)
    df = ticker.history(period="2d", interval="1h")
    
    if df.empty:
        return

    today = df.iloc[-24:] # Last 24 hours
    day_high = today['High'].max()
    day_low = today['Low'].min()
    close_price = today['Close'].iloc[-1]
    open_price = today['Open'].iloc[0]
    
    change = close_price - open_price
    direction = "🟢 UP" if change > 0 else "🔴 DOWN"
    
    msg = (
        f"📋 <b>DAILY MARKET REPORT (Gold)</b>\n\n"
        f"Open: {open_price:.2f}\n"
        f"Close: {close_price:.2f}\n"
        f"Day Move: {direction} ({change:.2f})\n\n"
        f"📊 <b>Day's Range:</b>\n"
        f"High: {day_high:.2f}\n"
        f"Low: {day_low:.2f}\n\n"
        f"<i>Market closed. Rest well, Mina!</i>"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()
