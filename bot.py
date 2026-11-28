import os
import requests
import yfinance as yf
import pandas as pd

# --- GET SECRETS FROM GITHUB ---
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

# --- FETCH FREE DATA (Using Yahoo Finance) ---
def get_data(symbol):
    ticker = yf.Ticker(symbol)
    # Get 5 days of 1-hour data for better accuracy
    df = ticker.history(period="5d", interval="1h") 
    return df

# --- CALCULATE RSI ---
def calculate_rsi(data, window=14):
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi.iloc[-1]

# --- CALCULATE ATR (For SL and TP) ---
def calculate_atr(data, window=14):
    high_low = data['High'] - data['Low']
    high_close = (data['High'] - data['Close'].shift()).abs()
    low_close = (data['Low'] - data['Close'].shift()).abs()
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    true_range = ranges.max(axis=1)
    atr = true_range.rolling(window=window).mean()
    return atr.iloc[-1]

# --- SEND TELEGRAM MESSAGE ---
def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message}
    requests.post(url, json=payload)

# --- MAIN LOGIC ---
def main():
    symbol = "GC=F" # Gold
    df = get_data(symbol)
    
    if df.empty:
        print("No data found.")
        return
        
    current_price = df['Close'].iloc[-1]
    rsi = calculate_rsi(df)
    atr = calculate_atr(df)
    
    # Strategy: RSI Overbought/Oversold + ATR for SL/TP
    if rsi > 70:
        # SHORT SETUP
        entry = current_price
        stop_loss = entry + (atr * 1.5) # SL is 1.5x ATR above entry
        take_profit = entry - (atr * 2.0) # TP is 2.0x ATR below entry (1:1.33 Risk/Reward)
        
        message = (
            f"🔴 GOLD SHORT SETUP\n"
            f"Entry: {entry:.2f}\n"
            f"Stop Loss: {stop_loss:.2f}\n"
            f"Take Profit: {take_profit:.2f}\n"
            f"RSI: {rsi:.2f} (Overbought)"
        )
        send_telegram(message)
        
    elif rsi < 30:
        # LONG SETUP
        entry = current_price
        stop_loss = entry - (atr * 1.5) # SL is 1.5x ATR below entry
        take_profit = entry + (atr * 2.0) # TP is 2.0x ATR above entry
        
        message = (
            f"🟢 GOLD LONG SETUP\n"
            f"Entry: {entry:.2f}\n"
            f"Stop Loss: {stop_loss:.2f}\n"
            f"Take Profit: {take_profit:.2f}\n"
            f"RSI: {rsi:.2f} (Oversold)"
        )
        send_telegram(message)
    else:
        print(f"RSI is {rsi:.2f}. No signal.")

if __name__ == "__main__":
    main()
