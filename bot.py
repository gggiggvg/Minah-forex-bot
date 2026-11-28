import os
import requests
import pandas as pd

# --- GET SECRETS FROM GITHUB ---
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

# --- FETCH FREE DATA (Using free Stooq API for Gold/Forex) ---
def get_data(symbol):
    # This fetches daily data for free without an API key
    url = f"https://stooq.com/q/d/l/?s={symbol}&i=d"
    df = pd.read_csv(url)
    return df

# --- CALCULATE RSI ---
def calculate_rsi(data, window=14):
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi.iloc[-1]

# --- SEND TELEGRAM MESSAGE ---
def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message}
    requests.post(url, json=payload)

# --- MAIN LOGIC ---
def main():
    # Symbol for Gold on Stooq is xauusd
    symbol = "xauusd"
    df = get_data(symbol)
    
    if df.empty:
        print("No data found.")
        return
        
    current_price = df['Close'].iloc[-1]
    rsi = calculate_rsi(df)
    
    # Simple Strategy: If RSI is overbought/oversold
    if rsi > 70:
        message = f"🔴 {symbol.upper()} OVERBOUGHT\nPrice: {current_price}\nRSI: {rsi:.2f}\nPossible Short Setup."
        send_telegram(message)
    elif rsi < 30:
        message = f"🟢 {symbol.upper()} OVERSOLD\nPrice: {current_price}\nRSI: {rsi:.2f}\nPossible Long Setup."
        send_telegram(message)
    else:
        print(f"RSI is {rsi:.2f}. No signal.")

if __name__ == "__main__":
    main()
