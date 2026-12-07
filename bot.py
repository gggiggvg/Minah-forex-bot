import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

# --- TEST SWITCH ---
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

def check_open_trades(current_data):
    if not os.path.exists(HISTORY_FILE): return
    df = pd.read_csv(HISTORY_FILE)
    if df.empty: return

    # Check ALL trades that aren't completely closed
    open_trades = df[df['Status'].isin(['OPEN', 'TP1_HIT', 'TP2_HIT'])]
    for index, trade in open_trades.iterrows():
        if trade['Pair'] not in current_data: continue
        current_price = current_data[trade['Pair']]['Close'].iloc[-1]
        
        msg_id = trade['MessageID'] if 'MessageID' in trade else None
        trade_id = trade['ID']
        
        if trade['Status'] == 'OPEN':
            if trade['Direction'] == 'LONG' and current_price >= trade['TP1']:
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
    current_data = {}
    for ticker, name in SYMBOLS.items():
        df = get_data(ticker, "15m", "1d")
        if not df.empty:
            current_data[ticker] = df
            
    # Check existing trades first (This will trigger the TP reply!)
    check_open_trades(current_data)

    if RUN_TEST:
        name = "BITCOIN"
        direction = "LONG"
        strategy_detail = "TEST: TP Tracking"
        
        entry = current_data["BTC-USD"]['Close'].iloc[-1]
        
        # TP1 is 1 dollar ABOVE entry to guarantee a hit on the next run
        sl = entry - 200 
        tp1 = entry + 1.0 
        tp2 = entry + 200
        tp3 = entry + 300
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
        return 

if __name__ == "__main__":
    main()
