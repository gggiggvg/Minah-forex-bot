import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

# --- TEST SWITCH ---
# Set this to False when you want the bot to go back to normal real trading
RUN_TEST = True 

SYMBOLS = {"GC=F": "GOLD", "EURUSD=X": "EURUSD", "BTC-USD": "BITCOIN"}

def send_telegram(message, reply_to=None):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"}
    if reply_to: payload["reply_to_message_id"] = reply_to
    response = requests.post(url, json=payload)
    if response.status_code == 200: return response.json()['result']['message_id']
    return None

def get_data(symbol, interval, period):
    return yf.Ticker(symbol).history(period=period, interval=interval)

def calculate_atr(data, window=14):
    high_low = data['High'] - data['Low']
    high_close = (data['High'] - data['Close'].shift()).abs()
    low_close = (data['Low'] - data['Close'].shift()).abs()
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    return ranges.max(axis=1).rolling(window=window).mean().iloc[-1]

def check_open_trades(current_data):
    if not os.path.exists(HISTORY_FILE): return
    df = pd.read_csv(HISTORY_FILE)
    if df.empty: return

    open_trades = df[df['Status'].isin(['OPEN', 'TP1_HIT', 'TP2_HIT'])]
    for index, trade in open_trades.iterrows():
        if trade['Pair'] not in current_data: continue
        current_price = current_data[trade['Pair']]['Close'].iloc[-1]
        
        msg_id = trade['MessageID'] if 'MessageID' in trade else None
        trade_id = trade['ID']
        
        if trade['Status'] == 'OPEN':
            if trade['Direction'] == 'LONG' and current_price <= trade['SL']:
                df.at[index, 'Status'] = 'LOSS'
                send_telegram(f"❌ <b>Trade #{trade_id} ({trade['Pair']})</b> hit Stop Loss.", reply_to=msg_id)
            elif trade['Direction'] == 'SHORT' and current_price >= trade['SL']:
                df.at[index, 'Status'] = 'LOSS'
                send_telegram(f"❌ <b>Trade #{trade_id} ({trade['Pair']})</b> hit Stop Loss.", reply_to=msg_id)
            
            elif trade['Direction'] == 'LONG' and current_price >= trade['TP1']:
                df.at[index, 'Status'] = 'TP1_HIT'
                send_telegram(f"✅ <b>Trade #{trade_id} hit TP1!</b>\n\n<i>Action: Move SL to Breakeven.</i>", reply_to=msg_id)
            elif trade['Direction'] == 'SHORT' and current_price <= trade['TP1']:
                df.at[index, 'Status'] = 'TP1_HIT'
                send_telegram(f"✅ <b>Trade #{trade_id} hit TP1!</b>\n\n<i>Action: Move SL to Breakeven.</i>", reply_to=msg_id)

        elif trade['Status'] == 'TP1_HIT':
            if trade['Direction'] == 'LONG' and current_price >= trade['TP2']:
                df.at[index, 'Status'] = 'TP2_HIT'
                send_telegram(f"✅ <b>Trade #{trade_id} hit TP2!</b>", reply_to=msg_id)
            elif trade['Direction'] == 'SHORT' and current_price <= trade['TP2']:
                df.at[index, 'Status'] = 'TP2_HIT'
                send_telegram(f"✅ <b>Trade #{trade_id} hit TP2!</b>", reply_to=msg_id)
                
        elif trade['Status'] == 'TP2_HIT':
            if trade['Direction'] == 'LONG' and current_price >= trade['TP3']:
                df.at[index, 'Status'] = 'WIN'
                send_telegram(f"🏆 <b>Trade #{trade_id} hit TP3! Full Win.</b>", reply_to=msg_id)
            elif trade['Direction'] == 'SHORT' and current_price <= trade['TP3']:
                df.at[index, 'Status'] = 'WIN'
                send_telegram(f"🏆 <b>Trade #{trade_id} hit TP3! Full Win.</b>", reply_to=msg_id)

        if trade['Status'] in ['OPEN', 'TP1_HIT'] and trade['Pair'] in current_data:
            df_chart = current_data[trade['Pair']]
            sma_20 = df_chart['Close'].rolling(window=20).mean().iloc[-1]
            
            if trade['Direction'] == 'LONG' and current_price < sma_20:
                send_telegram(f"⚠️ <b>WARNING: Trade #{trade_id} ({trade['Pair']})</b>\nPrice closed below 20 SMA. Consider moving SL to entry.", reply_to=msg_id)
            elif trade['Direction'] == 'SHORT' and current_price > sma_20:
                send_telegram(f"⚠️ <b>WARNING: Trade #{trade_id} ({trade['Pair']})</b>\nPrice closed above 20 SMA. Consider moving SL to entry.", reply_to=msg_id)

    df.to_csv(HISTORY_FILE, index=False)

def log_new_trade(pair, direction, strategy, entry, sl, tp1, tp2, tp3, message_id):
    if os.path.exists(HISTORY_FILE):
        df = pd.read_csv(HISTORY_FILE)
        trade_id = str(len(df) + 1).zfill(3)
    else:
        trade_id = "001"

    new_trade = pd.DataFrame([{
        'ID': trade_id, 'MessageID': message_id, 'Date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 
        'Pair': pair, 'Direction': direction, 'Strategy': strategy,
        'Entry': entry, 'SL': sl, 'TP1': tp1, 'TP2': tp2, 'TP3': tp3, 'Status': 'OPEN'
    }])
    
    if os.path.exists(HISTORY_FILE):
        new_trade.to_csv(HISTORY_FILE, mode='a', header=False, index=False)
    else:
        new_trade.to_csv(HISTORY_FILE, index=False)
    return trade_id

def main():
    now_utc = datetime.now(timezone.utc)
    is_weekend = now_utc.weekday() in [5, 6]

    current_data = {}
    for ticker, name in SYMBOLS.items():
        if is_weekend and name in ["GOLD", "EURUSD"]: continue
        df = get_data(ticker, "15m", "1d")
        if not df.empty:
            current_data[ticker] = df
            
    check_open_trades(current_data)

    # If Test Mode is ON, bypass the strategies and force a signal
    if RUN_TEST:
        name = "BITCOIN"
        direction = "LONG"
        strategy_detail = "TEST: ID Generation"
        entry = current_data["BTC-USD"]['Close'].iloc[-1]
        sl = entry - 100
        tp1, tp2, tp3 = entry + 100, entry + 200, entry + 300
        emoji = "🟢"
        
        if os.path.exists(HISTORY_FILE):
            df_count = pd.read_csv(HISTORY_FILE)
            next_id = str(len(df_count) + 1).zfill(3)
        else:
            next_id = "001"

        msg = (
            f"{emoji} <b>{name} {direction} SETUP (Trade #{next_id})</b>\n\n"
            f"🎯 <b>Setup:</b> {strategy_detail}\n"
            f"🚪 <b>Entry:</b> {entry:.4f}\n"
            f"🛑 <b>SL:</b> {sl:.4f}\n\n"
            f"💰 <b>TP1:</b> {tp1:.4f}\n"
            f"💰 <b>TP2:</b> {tp2:.4f}\n"
            f"💰 <b>TP3:</b> {tp3:.4f}"
        )
        tg_msg_id = send_telegram(msg) 
        
        if tg_msg_id:
            log_new_trade(name, direction, strategy_detail, entry, sl, tp1, tp2, tp3, tg_msg_id)
            print(f"Test Trade #{next_id} logged.")
        return # Exit the script after the test

    # --- NORMAL STRATEGY LOGIC ---
    for ticker, name in SYMBOLS.items():
        # ... (The normal logic stays exactly as it was, but won't run during the test)
        pass

if __name__ == "__main__":
    main()
