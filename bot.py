import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
HISTORY_FILE = "history.csv"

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
        
        df_chart = current_data[trade['Pair']]
        current_price = df_chart['Close'].iloc[-1]
        
        msg_id = trade['MessageID'] if 'MessageID' in trade else None
        trade_id = trade['ID']
        
        # --- TP AND SL CHECK ---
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

        # --- MARKET SHIFT WARNING ---
        if trade['Status'] in ['OPEN', 'TP1_HIT']:
            # Check for a strong reversal candle against our trade
            current_open = df_chart['Open'].iloc[-1]
            current_close = df_chart['Close'].iloc[-1]
            current_high = df_chart['High'].iloc[-1]
            current_low = df_chart['Low'].iloc[-1]
            
            if trade['Direction'] == 'LONG' and current_close < current_open:
                candle_size = current_open - current_close
                if candle_size > (current_open * 0.002): # Bearish candle bigger than 0.2%
                    send_telegram(f"⚠️ <b>MARKET SHIFT WARNING: Trade #{trade_id}</b>\nStrong bearish candle detected against your LONG. Consider moving SL to entry.", reply_to=msg_id)
            
            elif trade['Direction'] == 'SHORT' and current_close > current_open:
                candle_size = current_close - current_open
                if candle_size > (current_open * 0.002): # Bullish candle bigger than 0.2%
                    send_telegram(f"⚠️ <b>MARKET SHIFT WARNING: Trade #{trade_id}</b>\nStrong bullish candle detected against your SHORT. Consider moving SL to entry.", reply_to=msg_id)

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
            
    # Check existing trades first (This will trigger the TP/SL replies!)
    check_open_trades(current_data)

    for ticker, name in SYMBOLS.items():
        if is_weekend and name in ["GOLD", "EURUSD"]: continue

        df_1h = get_data(ticker, "1h", "5d")
        df_15m = get_data(ticker, "15m", "2d")
        
        if df_1h.empty or df_15m.empty or len(df_15m) < 30: continue

        current_price = df_15m['Close'].iloc[-1]
        sma_20 = df_15m['Close'].rolling(window=20).mean().iloc[-1]
        trend_up = current_price > sma_20
        
        swing_high = df_15m['High'].iloc[-10:-1].max()
        swing_low = df_15m['Low'].iloc[-10:-1].min()
        bos_up = current_price > swing_high
        bos_down = current_price < swing_low

        prev_1h_high = df_1h['High'].iloc[-2]
        prev_1h_low = df_1h['Low'].iloc[-2]
        bullish_crt = df_1h['Low'].iloc[-1] < prev_1h_low and df_1h['Close'].iloc[-1] > prev_1h_low
        bearish_crt = df_1h['High'].iloc[-1] > prev_1h_high and df_1h['Close'].iloc[-1] < prev_1h_high

        bull_fvg = df_15m['Low'].iloc[-1] > df_15m['High'].iloc[-3]
        bear_fvg = df_15m['High'].iloc[-1] < df_15m['Low'].iloc[-3]
        
        bull_ob = df_15m['Close'].iloc[-3] < df_15m['Open'].iloc[-3] and df_15m['Close'].iloc[-1] > df_15m['Open'].iloc[-1]
        bear_ob = df_15m['Close'].iloc[-3] > df_15m['Open'].iloc[-3] and df_15m['Close'].iloc[-1] < df_15m['Open'].iloc[-1]

        tbs_long = df_15m['Low'].iloc[-1] < swing_low and current_price > swing_low
        tbs_short = df_15m['High'].iloc[-1] > swing_high and current_price < swing_high

        pullback_long = trend_up and df_15m['Low'].iloc[-2] < sma_20 and current_price > sma_20
        pullback_short = not trend_up and df_15m['High'].iloc[-2] > sma_20 and current_price < sma_20

        atr = calculate_atr(df_15m)
        sl_buffer = atr * 1.5 

        direction = None
        strategy_detail = ""
        is_late_signal = False
        
        if (bullish_crt or bos_up or pullback_long) and (tbs_long or bull_fvg or bull_ob):
            direction = "LONG"
            strategy_detail = "Bullish Confluence: "
            if bullish_crt: strategy_detail += "CRT + "
            if bos_up: strategy_detail += "BOS + "
            if tbs_long: strategy_detail += "TBS Sweep + "
            if bull_fvg: strategy_detail += "FVG + "
            if bull_ob: strategy_detail += "Order Block + "
            if pullback_long: strategy_detail += "Pullback Bounce + "
            strategy_detail = strategy_detail.rstrip("+ ")

            entry = current_price
            sl = df_15m['Low'].iloc[-1] - sl_buffer
            
            candle_size = df_15m['High'].iloc[-1] - df_15m['Low'].iloc[-1]
            if candle_size > (atr * 1.5): is_late_signal = True

            risk = entry - sl
            tp1, tp2, tp3 = entry + (risk*1.5), entry + (risk*2.5), entry + (risk*4.0)
            emoji = "🟢"

        elif (bearish_crt or bos_down or pullback_short) and (tbs_short or bear_fvg or bear_ob):
            direction = "SHORT"
            strategy_detail = "Bearish Confluence: "
            if bearish_crt: strategy_detail += "CRT + "
            if bos_down: strategy_detail += "BOS + "
            if tbs_short: strategy_detail += "TBS Sweep + "
            if bear_fvg: strategy_detail += "FVG + "
            if bear_ob: strategy_detail += "Order Block + "
            if pullback_short: strategy_detail += "Pullback Bounce + "
            strategy_detail = strategy_detail.rstrip("+ ")

            entry = current_price
            sl = df_15m['High'].iloc[-1] + sl_buffer
            
            candle_size = df_15m['High'].iloc[-1] - df_15m['Low'].iloc[-1]
            if candle_size > (atr * 1.5): is_late_signal = True

            risk = sl - entry
            tp1, tp2, tp3 = entry - (risk*1.5), entry - (risk*2.5), entry - (risk*4.0)
            emoji = "🔴"

        if direction:
            if is_late_signal:
                msg = f"⚠️ <b>LATE SIGNAL: {name} {direction}</b>\nSetup: {strategy_detail}\n❌ Do not enter. Wait for pullback."
                send_telegram(msg)
            else:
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
                    print(f"Trade #{next_id} logged.")

if __name__ == "__main__":
    main()
