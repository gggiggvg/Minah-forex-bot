import os
import requests
import yfinance as yf
import pandas as pd

# --- GET SECRETS FROM GITHUB ---
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

# --- FETCH FREE DATA (Using Yahoo Finance) ---
def get_data(symbol):
    # Yahoo Finance uses GC=F for Gold
    ticker = yf.Ticker(symbol)
    df = ticker.history(period="1mo", interval="1h") # Gets 1 month of 1-hour data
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
    # Symbol for Gold on Yahoo Finance is GC=F
    symbol = "GC=F" 
    df = get_data(symbol)
    
    if df.empty:
        print("No data found.")
        return
        
    current_price = df['Close'].iloc[-1]
    rsi = calculate_rsi(df)
    
    # Simple Strategy: If RSI is overbought/oversold
    if rsi > 70:
        message = f"🔴 GOLD OVERBOUGHT\nPrice: {current_price:.2f}\nRSI: {rsi:.2f}\nPossible Short Setup."
        send_telegram(message)
    elif rsi < 30:
        message = f"🟢 GOLD OVERSOLD\nPrice: {current_price:.2f}\nRSI: {rsi:.2f}\nPossible Long Setup."
        send_telegram(message)
    else:
        print(f"RSI is {rsi:.2f}. No signal.")

if __name__ == "__main__":
    main()
