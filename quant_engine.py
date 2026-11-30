"""
量化策略引擎、技術指標計算與回測模組 (Quantitative Strategy Engine & Backtester)
整合自 quan 量化系統，原生優化適配台股 (手續費 0.1425%、證券交易稅 0.3%) 與美股市場。
"""

import pandas as pd
import numpy as np
from datetime import datetime

# ==========================================
# 1. 技術指標計算 (Technical Indicators)
# ==========================================

def calculate_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    計算完整技術指標集：
    - 移動平均線 (SMA 5, 10, 20, 60)
    - 相對強弱指標 (RSI 14)
    - 隨機指標 (KD 9, 3, 3)
    - 指數平滑異同移動平均線 (MACD 12, 26, 9)
    - 布林通道 (Bollinger Bands 20, 2 std)
    - 支撐與壓力位 (Support & Resistance)
    """
    df = df.copy()
    
    # 確保欄位名稱標準化小寫
    col_map = {c: c.lower() for c in df.columns}
    df.rename(columns=col_map, inplace=True)

    if 'close' not in df.columns:
        return df

    # 1. 移動平均線 (SMA)
    for p in [5, 10, 20, 60]:
        df[f'sma_{p}'] = df['close'].rolling(window=p, min_periods=1).mean()

    # 2. RSI (14)
    delta = df['close'].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(com=13, adjust=False).mean()
    avg_loss = loss.ewm(com=13, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    df['rsi'] = 100 - (100 / (1 + rs))

    # 3. KD 隨機指標 (9, 3, 3)
    if 'high' in df.columns and 'low' in df.columns:
        low_min = df['low'].rolling(window=9, min_periods=1).min()
        high_max = df['high'].rolling(window=9, min_periods=1).max()
        rsv = ((df['close'] - low_min) / (high_max - low_min + 1e-9)) * 100
        
        # 傳統台股 KD 計算：K = 2/3 * K_prev + 1/3 * RSV
        k_vals = []
        d_vals = []
        k_curr = 50.0
        d_curr = 50.0
        for r in rsv:
            if np.isnan(r):
                r = 50.0
            k_curr = (2/3) * k_curr + (1/3) * r
            d_curr = (2/3) * d_curr + (1/3) * k_curr
            k_vals.append(k_curr)
            d_vals.append(d_curr)
        df['k'] = k_vals
        df['d'] = d_vals
    else:
        df['k'] = 50.0
        df['d'] = 50.0

    # 4. MACD (12, 26, 9)
    ema12 = df['close'].ewm(span=12, adjust=False).mean()
    ema26 = df['close'].ewm(span=26, adjust=False).mean()
    df['dif'] = ema12 - ema26
    df['macd_signal'] = df['dif'].ewm(span=9, adjust=False).mean()
    df['macd_hist'] = (df['dif'] - df['macd_signal']) * 2

    # 5. 布林通道 (Bollinger Bands: 20, 2)
    bb_mid = df['close'].rolling(window=20, min_periods=1).mean()
    bb_std = df['close'].rolling(window=20, min_periods=1).std().fillna(0)
    df['bb_mid'] = bb_mid
    df['bb_upper'] = bb_mid + 2 * bb_std
    df['bb_lower'] = bb_mid - 2 * bb_std
    df['bb_width'] = ((df['bb_upper'] - df['bb_lower']) / (bb_mid + 1e-9)) * 100

    # 6. 近 20 日波段支撐與壓力
    if 'low' in df.columns and 'high' in df.columns:
        df['support_20d'] = df['low'].rolling(window=20, min_periods=1).min()
        df['resistance_20d'] = df['high'].rolling(window=20, min_periods=1).max()
    else:
        df['support_20d'] = df['close'].rolling(window=20, min_periods=1).min()
        df['resistance_20d'] = df['close'].rolling(window=20, min_periods=1).max()

    return df


# ==========================================
# 2. 策略信號生成 (Strategy Signal Generator)
# ==========================================

def generate_signals(df: pd.DataFrame, strategy_name: str = "ma_cross") -> pd.DataFrame:
    """
    根據指定策略生成交易信號：
    - signal: 1 (買進/作多), -1 (賣出/平倉), 0 (無動作/維持現狀)
    """
    df = df.copy()
    df['signal'] = 0

    if len(df) < 5:
        return df

    if strategy_name == "ma_cross":
        # 5MA / 20MA 均線交叉
        # 黃金交叉: 5MA 上穿 20MA
        golden = (df['sma_5'] > df['sma_20']) & (df['sma_5'].shift(1) <= df['sma_20'].shift(1))
        # 死亡交叉: 5MA 下穿 20MA
        death = (df['sma_5'] < df['sma_20']) & (df['sma_5'].shift(1) >= df['sma_20'].shift(1))
        df.loc[golden, 'signal'] = 1
        df.loc[death, 'signal'] = -1

    elif strategy_name == "rsi":
        # RSI 14: 超賣區 (<30) 向上突破買進，超買區 (>70) 向下跌破賣出
        oversold_bounce = (df['rsi'] > 30) & (df['rsi'].shift(1) <= 30)
        overbought_fall = (df['rsi'] < 70) & (df['rsi'].shift(1) >= 70)
        df.loc[oversold_bounce, 'signal'] = 1
        df.loc[overbought_fall, 'signal'] = -1

    elif strategy_name == "kd":
        # KD 隨機指標: 低檔 (K < 30) 黃金交叉買進，高檔 (K > 75) 死亡交叉賣出
        kd_golden = (df['k'] > df['d']) & (df['k'].shift(1) <= df['d'].shift(1)) & (df['k'] < 40)
        kd_death = (df['k'] < df['d']) & (df['k'].shift(1) >= df['d'].shift(1)) & (df['k'] > 70)
        df.loc[kd_golden, 'signal'] = 1
        df.loc[kd_death, 'signal'] = -1

    elif strategy_name == "bollinger":
        # 布林通道逆勢策略: 價格跌破下軌後反彈站回買進，觸及或突破上軌賣出
        bb_buy = (df['close'] > df['bb_lower']) & (df['close'].shift(1) <= df['bb_lower'].shift(1))
        bb_sell = (df['close'] >= df['bb_upper'])
        df.loc[bb_buy, 'signal'] = 1
        df.loc[bb_sell, 'signal'] = -1

    elif strategy_name == "macd":
        # MACD 柱狀體交叉策略: DIF 上穿 MACD 信號線買進，下穿賣出
        macd_golden = (df['dif'] > df['macd_signal']) & (df['dif'].shift(1) <= df['macd_signal'].shift(1))
        macd_death = (df['dif'] < df['macd_signal']) & (df['dif'].shift(1) >= df['macd_signal'].shift(1))
        df.loc[macd_golden, 'signal'] = 1
        df.loc[macd_death, 'signal'] = -1

    return df


# ==========================================
# 3. K線型態識別 (Pattern Recognition)
# ==========================================

def identify_recent_patterns(df: pd.DataFrame) -> list:
    """
    識別近期 K 線關鍵型態 (十字星、錘子線、射擊之星、吞噬型態等)
    """
    if len(df) < 3 or 'open' not in df.columns or 'high' not in df.columns or 'low' not in df.columns:
        return []

    patterns = []
    # 檢查最後 5 根 K 棒
    sub = df.tail(5).copy()

    for idx, row in sub.iterrows():
        date_str = idx.strftime("%m/%d") if hasattr(idx, 'strftime') else str(idx)[-5:]
        o, h, l, c = row['open'], row['high'], row['low'], row['close']
        total_range = h - l
        if total_range <= 0:
            continue
        body = abs(c - o)
        upper_shadow = h - max(o, c)
        lower_shadow = min(o, c) - l

        # 1. 十字星 (Doji)
        if body / total_range < 0.1:
            patterns.append({
                "date": date_str,
                "name": "十字星 (Doji)",
                "sentiment": "neutral",
                "desc": "多空勢均力敵，面臨短線方向變盤點"
            })
        # 2. 錘子線 (Hammer - 看漲反轉)
        elif lower_shadow > body * 2 and upper_shadow < body * 0.4 and c > l + total_range * 0.5:
            patterns.append({
                "date": date_str,
                "name": "多頭錘子線 (Hammer)",
                "sentiment": "bullish",
                "desc": "下影線長且有逢低買盤支撐，具短線止跌反彈訊號"
            })
        # 3. 射擊之星 / 倒錘子 (Shooting Star - 看跌反轉)
        elif upper_shadow > body * 2 and lower_shadow < body * 0.4 and c < l + total_range * 0.5:
            patterns.append({
                "date": date_str,
                "name": "射擊之星 (Shooting Star)",
                "sentiment": "bearish",
                "desc": "高檔爆發沉重調節賣壓，上方壓力浮現"
            })

    # 去重保留最新型態
    unique_patterns = []
    seen = set()
    for p in reversed(patterns):
        key = f"{p['date']}_{p['name']}"
        if key not in seen:
            seen.add(key)
            unique_patterns.append(p)

    return unique_patterns[:4]


# ==========================================
# 4. 回測執行引擎 (Quant Backtest Engine)
# ==========================================

def run_backtest_simulation(
    df: pd.DataFrame,
    strategy_name: str = "ma_cross",
    initial_capital: float = 1_000_000.0,
    commission_rate: float = 0.001425, # 台股手續費 0.1425%
    tax_rate: float = 0.003,            # 台股證交稅 0.3%
    stop_loss_pct: float = 0.08,        # 停損 8%
    take_profit_pct: float = 0.20       # 停利 20%
) -> dict:
    """
    執行完整策略回測計算，扣除交易稅費，計算勝率、盈虧比、MDD、夏普比率。
    """
    if df.empty or len(df) < 10:
        return {"success": False, "message": "歷史數據筆數不足進行策略回測"}

    # 1. 技術指標與信號
    df_calc = calculate_technical_indicators(df)
    df_calc = generate_signals(df_calc, strategy_name)

    capital = initial_capital
    position = 0.0
    entry_price = 0.0
    entry_date = None
    trades = []
    equity_curve = []
    highest_price_in_pos = 0.0

    for i in range(len(df_calc)):
        row = df_calc.iloc[i]
        date_val = df_calc.index[i]
        date_str = date_val.strftime("%Y-%m-%d") if hasattr(date_val, 'strftime') else str(date_val)[:10]
        price = float(row['close'])
        signal = int(row.get('signal', 0))

        # 當前權益
        equity = capital + (position * price)
        equity_curve.append({"date": date_str, "equity": equity})

        # 持倉監控：檢查停損或停利
        if position > 0:
            highest_price_in_pos = max(highest_price_in_pos, price)
            ret_from_entry = (price - entry_price) / entry_price

            # 停損出場
            if stop_loss_pct and ret_from_entry <= -stop_loss_pct:
                sell_val = position * price
                comm = sell_val * commission_rate
                tax = sell_val * tax_rate
                net_proceeds = sell_val - comm - tax
                capital += net_proceeds
                profit = (price - entry_price) * position - (entry_price * position * commission_rate) - (comm + tax)
                trades.append({
                    "entry_date": entry_date,
                    "entry_price": round(entry_price, 2),
                    "exit_date": date_str,
                    "exit_price": round(price, 2),
                    "shares": int(position),
                    "return_pct": round(ret_from_entry * 100, 2),
                    "profit": round(profit, 0),
                    "reason": "觸發紀律停損 (-8%)"
                })
                position = 0.0
                continue

            # 停利出場
            if take_profit_pct and ret_from_entry >= take_profit_pct:
                sell_val = position * price
                comm = sell_val * commission_rate
                tax = sell_val * tax_rate
                net_proceeds = sell_val - comm - tax
                capital += net_proceeds
                profit = (price - entry_price) * position - (entry_price * position * commission_rate) - (comm + tax)
                trades.append({
                    "entry_date": entry_date,
                    "entry_price": round(entry_price, 2),
                    "exit_date": date_str,
                    "exit_price": round(price, 2),
                    "shares": int(position),
                    "return_pct": round(ret_from_entry * 100, 2),
                    "profit": round(profit, 0),
                    "reason": "達到目標停利點 (+20%)"
                })
                position = 0.0
                continue

        # 訊號驅動買賣
        if signal == 1 and position == 0:
            # 買入信號：以目前可用資金全力買入 (留存手續費緩衝)
            investable = capital * 0.98
            shares = int(investable / price)
            if shares > 0:
                cost = shares * price
                comm = cost * commission_rate
                if capital >= cost + comm:
                    capital -= (cost + comm)
                    position = shares
                    entry_price = price
                    entry_date = date_str
                    highest_price_in_pos = price

        elif signal == -1 and position > 0:
            # 賣出信號：依策略平倉
            sell_val = position * price
            comm = sell_val * commission_rate
            tax = sell_val * tax_rate
            net_proceeds = sell_val - comm - tax
            capital += net_proceeds
            ret = (price - entry_price) / entry_price
            profit = (price - entry_price) * position - (entry_price * position * commission_rate) - (comm + tax)
            trades.append({
                "entry_date": entry_date,
                "entry_price": round(entry_price, 2),
                "exit_date": date_str,
                "exit_price": round(price, 2),
                "shares": int(position),
                "return_pct": round(ret * 100, 2),
                "profit": round(profit, 0),
                "reason": "策略指標反向平倉"
            })
            position = 0.0

    # 期末若有持倉，以最後收盤價結算統計
    if position > 0:
        final_row = df_calc.iloc[-1]
        final_price = float(final_row['close'])
        final_date = df_calc.index[-1].strftime("%Y-%m-%d") if hasattr(df_calc.index[-1], 'strftime') else str(df_calc.index[-1])[:10]
        sell_val = position * final_price
        comm = sell_val * commission_rate
        tax = sell_val * tax_rate
        capital += (sell_val - comm - tax)
        ret = (final_price - entry_price) / entry_price
        profit = (final_price - entry_price) * position - (entry_price * position * commission_rate) - (comm + tax)
        trades.append({
            "entry_date": entry_date,
            "entry_price": round(entry_price, 2),
            "exit_date": final_date,
            "exit_price": round(final_price, 2),
            "shares": int(position),
            "return_pct": round(ret * 100, 2),
            "profit": round(profit, 0),
            "reason": "回測期末部位浮動結算"
        })
        position = 0.0

    # 4. 績效統計指標計算
    total_return_pct = round(((capital - initial_capital) / initial_capital) * 100, 2)
    
    # 基準標的買進持有報酬率 (Benchmark Return)
    first_close = float(df_calc.iloc[0]['close'])
    last_close = float(df_calc.iloc[-1]['close'])
    benchmark_return_pct = round(((last_close - first_close) / first_close) * 100, 2)

    # 勝率與盈虧比
    win_trades = [t for t in trades if t['profit'] > 0]
    loss_trades = [t for t in trades if t['profit'] <= 0]
    total_trades_count = len(trades)
    win_rate_pct = round((len(win_trades) / total_trades_count * 100), 1) if total_trades_count > 0 else 0.0

    total_win_dollars = sum(t['profit'] for t in win_trades)
    total_loss_dollars = abs(sum(t['profit'] for t in loss_trades))
    profit_factor = round(total_win_dollars / (total_loss_dollars + 1e-6), 2) if total_loss_dollars > 0 else (99.0 if total_win_dollars > 0 else 0.0)

    # 計算最大回撤 (MDD) 與夏普比率
    eq_series = pd.Series([e['equity'] for e in equity_curve])
    running_max = eq_series.cummax()
    drawdowns = (eq_series - running_max) / running_max
    max_drawdown_pct = round(float(drawdowns.min()) * 100, 2) if not drawdowns.empty else 0.0

    daily_pct = eq_series.pct_change().dropna()
    if not daily_pct.empty and daily_pct.std() > 0:
        sharpe_ratio = round(float((daily_pct.mean() / daily_pct.std()) * np.sqrt(252)), 2)
    else:
        sharpe_ratio = 0.0

    # 5. 最新即時信號與診斷
    latest = df_calc.iloc[-1]
    curr_price = round(float(latest['close']), 2)
    curr_sma5 = round(float(latest.get('sma_5', curr_price)), 2)
    curr_sma20 = round(float(latest.get('sma_20', curr_price)), 2)
    curr_rsi = round(float(latest.get('rsi', 50)), 1)
    curr_k = round(float(latest.get('k', 50)), 1)
    curr_d = round(float(latest.get('d', 50)), 1)
    curr_bb_upper = round(float(latest.get('bb_upper', curr_price)), 2)
    curr_bb_lower = round(float(latest.get('bb_lower', curr_price)), 2)
    curr_support = round(float(latest.get('support_20d', curr_price)), 2)
    curr_resistance = round(float(latest.get('resistance_20d', curr_price)), 2)

    # 判斷當前信號方向
    if strategy_name == "ma_cross":
        if curr_sma5 > curr_sma20:
            sig_action = "BUY"
            sig_label = "偏多續抱 / 買進 (Bullish)"
            sig_badge = "badge-bullish"
            sig_reason = f"5MA ({curr_sma5}) 位於 20MA ({curr_sma20}) 之上，均線呈現多頭排列波段看多"
        else:
            sig_action = "SELL"
            sig_label = "偏空觀望 / 賣出 (Bearish)"
            sig_badge = "badge-bearish"
            sig_reason = f"5MA ({curr_sma5}) 跌破 20MA ({curr_sma20})，短均線蓋頭反壓，建議保守觀望"

    elif strategy_name == "rsi":
        if curr_rsi < 35:
            sig_action = "BUY"
            sig_label = "超賣築底 / 逢低布局 (Oversold)"
            sig_badge = "badge-bullish"
            sig_reason = f"RSI 目前為 {curr_rsi}，進入超賣低檔區間，短線醞釀技術性反彈"
        elif curr_rsi > 70:
            sig_action = "SELL"
            sig_label = "超買過熱 / 獲利了結 (Overbought)"
            sig_badge = "badge-bearish"
            sig_reason = f"RSI 目前為 {curr_rsi}，進入過熱超買警示區，追高風險偏高"
        else:
            sig_action = "HOLD"
            sig_label = "中性整理 / 持續追蹤 (Neutral)"
            sig_badge = "badge-neutral"
            sig_reason = f"RSI 處於中性區間 {curr_rsi}，多空力道平衡，等待放量突破"

    elif strategy_name == "kd":
        if curr_k > curr_d:
            sig_action = "BUY"
            sig_label = "多頭排列 (K > D)"
            sig_badge = "badge-bullish"
            sig_reason = f"K值 ({curr_k}) 大於 D值 ({curr_d})，短線動能偏多持續上攻"
        else:
            sig_action = "SELL"
            sig_label = "空頭整理 (K < D)"
            sig_badge = "badge-bearish"
            sig_reason = f"K值 ({curr_k}) 小於 D值 ({curr_d})，動能轉弱，留意回測支撐"

    elif strategy_name == "bollinger":
        if curr_price <= curr_bb_lower * 1.01:
            sig_action = "BUY"
            sig_label = "觸及下軌 (Oversold Bounce)"
            sig_badge = "badge-bullish"
            sig_reason = f"股價 ({curr_price}) 逼近布林下軌 ({curr_bb_lower})，均值回歸勝率較高"
        elif curr_price >= curr_bb_upper * 0.99:
            sig_action = "SELL"
            sig_label = "逼近上軌 (Upper Band Resistance)"
            sig_badge = "badge-bearish"
            sig_reason = f"股價 ({curr_price}) 觸及布林上軌 ({curr_bb_upper}) 壓力，留意壓回"
        else:
            sig_action = "HOLD"
            sig_label = "通道內震盪 (In Channel)"
            sig_badge = "badge-neutral"
            sig_reason = f"股價在布林帶中軌與上軌間運行，波動率正常"

    elif strategy_name == "macd":
        macd_dif = round(float(latest.get('dif', 0)), 2)
        macd_sig = round(float(latest.get('macd_signal', 0)), 2)
        if macd_dif > macd_sig:
            sig_action = "BUY"
            sig_label = "MACD 多頭金叉"
            sig_badge = "badge-bullish"
            sig_reason = f"DIF ({macd_dif}) 位於 DEA ({macd_sig}) 之上，柱狀體翻紅，趨勢向上擴張"
        else:
            sig_action = "SELL"
            sig_label = "MACD 死叉向下"
            sig_badge = "badge-bearish"
            sig_reason = f"DIF ({macd_dif}) 低於 DEA ({macd_sig})，柱體翻綠，多方動能降溫"

    else:
        sig_action = "HOLD"
        sig_label = "中性持有"
        sig_badge = "badge-neutral"
        sig_reason = "指標中性，無明確轉折點"

    # 型態識別
    patterns = identify_recent_patterns(df_calc)

    return {
        "success": True,
        "strategy": strategy_name,
        "strategy_label": {
            "ma_cross": "雙均線交叉 (5MA / 20MA Cross)",
            "rsi": "RSI 超買超賣逆勢反轉 (RSI 14)",
            "kd": "KD 隨機指標黃金交叉 (KD 9,3,3)",
            "bollinger": "布林通道軌道突破 (Bollinger Bands)",
            "macd": "MACD 趨勢柱狀體交叉 (MACD 12,26,9)"
        }.get(strategy_name, strategy_name),
        "metrics": {
            "total_return_pct": total_return_pct,
            "benchmark_return_pct": benchmark_return_pct,
            "win_rate_pct": win_rate_pct,
            "profit_factor": profit_factor,
            "max_drawdown_pct": max_drawdown_pct,
            "sharpe_ratio": sharpe_ratio,
            "total_trades": total_trades_count,
            "win_trades": len(win_trades),
            "loss_trades": len(loss_trades),
            "final_equity": round(capital, 0),
            "initial_capital": initial_capital
        },
        "current_signal": {
            "action": sig_action,
            "label": sig_label,
            "badge_class": sig_badge,
            "reason": sig_reason,
            "price": curr_price,
            "indicators": {
                "sma_5": curr_sma5,
                "sma_20": curr_sma20,
                "rsi": curr_rsi,
                "k": curr_k,
                "d": curr_d,
                "bb_upper": curr_bb_upper,
                "bb_lower": curr_bb_lower,
                "support": curr_support,
                "resistance": curr_resistance
            }
        },
        "patterns": patterns,
        "trades": list(reversed(trades)) # 最新交易放最前
    }


# ==========================================
# 5. AI 綜合買賣決策評級與點位計算 (AI Decision Engine)
# ==========================================

def evaluate_stock_decision(df: pd.DataFrame, dcf_data: dict = None) -> dict:
    """
    AI 多維量化綜合買賣決策評級與點位計算：
    綜合趨勢、動能、均線排列、MACD、布林與 DCF 估值，
    產出 0~100 分綜合評分、明確操作決策 (強力買進/偏多買進/中性觀望/偏空減碼/強力賣出)
    以及具體建議進場價、停損價、目標停利價與風險報酬比。
    """
    if df.empty or len(df) < 10:
        return {
            "available": False,
            "rating": "HOLD",
            "rating_label": "數據不足",
            "score": 50,
            "badge_class": "badge-neutral",
            "action_plan": "歷史數據過短，暫無明確評級",
            "suggested_entry": 0,
            "stop_loss": 0,
            "take_profit": 0,
            "risk_reward_ratio": "1 : 1",
            "reasons": ["歷史量價走勢不足以支持多因子決策評分"]
        }

    df_calc = calculate_technical_indicators(df)
    latest = df_calc.iloc[-1]
    p = round(float(latest['close']), 2)
    sma5 = round(float(latest.get('sma_5', p)), 2)
    sma10 = round(float(latest.get('sma_10', p)), 2)
    sma20 = round(float(latest.get('sma_20', p)), 2)
    sma60 = round(float(latest.get('sma_60', p)), 2)
    k = round(float(latest.get('k', 50)), 1)
    d = round(float(latest.get('d', 50)), 1)
    rsi = round(float(latest.get('rsi', 50)), 1)
    dif = round(float(latest.get('dif', 0)), 2)
    sig = round(float(latest.get('macd_signal', 0)), 2)
    hist = round(float(latest.get('macd_hist', 0)), 2)
    bb_upper = round(float(latest.get('bb_upper', p * 1.05)), 2)
    bb_mid = round(float(latest.get('bb_mid', p)), 2)
    bb_lower = round(float(latest.get('bb_lower', p * 0.95)), 2)
    sup = round(float(latest.get('support_20d', p * 0.94)), 2)
    res = round(float(latest.get('resistance_20d', p * 1.08)), 2)

    score = 50
    reasons = []

    # 1. 趨勢面因子 (Trend: 30 分)
    trend_score = 50
    if p >= sma5:
        score += 5
        trend_score += 15
    else:
        score -= 5
        trend_score -= 15

    if sma5 >= sma20:
        score += 10
        trend_score += 20
        reasons.append(f"5MA ({sma5}) 位於 20MA ({sma20}) 之上，短中期呈現多頭格局")
    else:
        score -= 10
        trend_score -= 20
        reasons.append(f"5MA ({sma5}) 跌破 20MA ({sma20})，短均線下彎蓋頭反壓")

    if sma20 >= sma60:
        score += 10
        trend_score += 15
        reasons.append(f"月線 ({sma20}) 高於季線 ({sma60})，中長期多方保護格局穩固")
    else:
        score -= 10
        trend_score -= 15
        reasons.append(f"月線 ({sma20}) 位於季線 ({sma60}) 之下，波段趨勢尚未脫離空頭整理")

    # 2. 動能指標因子 (Momentum: 25 分)
    momentum_score = 50
    if k > d:
        if k < 35:
            score += 12
            momentum_score += 25
            reasons.append(f"KD 指標於低檔區黃金交叉 (K:{k} > D:{d})，具備強烈築底反彈契機")
        else:
            score += 8
            momentum_score += 15
            reasons.append(f"KD 隨機指標偏多向上擴張 (K:{k} > D:{d})，短線多頭動能延續")
    else:
        if k > 75:
            score -= 12
            momentum_score -= 25
            reasons.append(f"KD 指標於高檔超買區死亡交叉 (K:{k} < D:{d})，慎防主力獲利了結調節賣壓")
        else:
            score -= 8
            momentum_score -= 15
            reasons.append(f"KD 指標偏空死叉向下 (K:{k} < D:{d})，短線動能處於降溫修正")

    if 48 <= rsi <= 68:
        score += 6
        momentum_score += 10
    elif rsi < 35:
        score += 5
        momentum_score += 15
        reasons.append(f"RSI 為 {rsi} 進入超賣超跌區間，下檔買盤支撐逐步浮現")
    elif rsi > 75:
        score -= 8
        momentum_score -= 20
        reasons.append(f"RSI 達到 {rsi} 極度過熱警戒，追價風險偏高")
    else:
        score -= 4
        momentum_score -= 5

    # 3. MACD 趨勢擴張與布林通道 (MACD & Bands: 25 分)
    macd_score = 50
    if dif > sig:
        score += 8
        macd_score += 20
        reasons.append(f"MACD 柱狀體翻紅且快線上穿慢線 (DIF:{dif} > DEA:{sig})，趨勢處於多方擴張期")
    else:
        score -= 8
        macd_score -= 20
        reasons.append(f"MACD 柱狀體翻綠死叉向下 (DIF:{dif} < DEA:{sig})，多方攻勢暫歇")

    if p >= bb_mid:
        score += 5
        macd_score += 10
    else:
        score -= 5
        macd_score -= 10

    # 4. DCF 內在估值與安全邊際 (Valuation: 20 分)
    valuation_score = 50
    if dcf_data and dcf_data.get("available"):
        fair = dcf_data.get("fair_value", p)
        margin = dcf_data.get("margin_of_safety_pct", 0)
        if margin > 15:
            score += 12
            valuation_score += 30
            reasons.append(f"DCF 估值模型顯示具備 {margin}% 實質安全邊際 (合理公允價 ${fair})，價值低估")
        elif margin < -15:
            score -= 12
            valuation_score -= 30
            reasons.append(f"股價大幅超越 DCF 公允價值 (${fair})，估值折價為 {margin}%，估值偏高")
        else:
            valuation_score += 5
    else:
        # 以波段支撐位作為價值保護依據
        if p <= sup * 1.02:
            score += 6
            valuation_score += 15
            reasons.append(f"股價逼近 20 日波段強力支撐位 (${sup})，具備下檔保護墊")

    # 正規化總得分 (0 ~ 100)
    final_score = int(max(5, min(95, score)))
    trend_score = int(max(10, min(95, trend_score)))
    momentum_score = int(max(10, min(95, momentum_score)))
    macd_score = int(max(10, min(95, macd_score)))
    valuation_score = int(max(10, min(95, valuation_score)))

    # 判定評級標籤與建議操作方案
    if final_score >= 80:
        rating = "STRONG_BUY"
        rating_label = "強力買進 (Strong Buy)"
        badge_class = "badge-strong-buy"
        action_plan = "多重指標強烈共振看多，趨勢與動能雙優，建議積極順勢布局！"
    elif final_score >= 65:
        rating = "BUY"
        rating_label = "偏多買進 (Buy)"
        badge_class = "badge-buy"
        action_plan = "技術架構偏多，建議逢短線拉回支撐時分批布局進場。"
    elif final_score >= 42:
        rating = "HOLD"
        rating_label = "中性觀望 / 續抱 (Hold)"
        badge_class = "badge-hold"
        action_plan = "多空力道平衡震盪整理，持股者續抱設定防守，未持股者靜待突破。"
    elif final_score >= 28:
        rating = "SELL"
        rating_label = "偏空減碼 (Sell)"
        badge_class = "badge-sell"
        action_plan = "短線破線轉弱且動能疲乏，建議持股逢反彈逢高減碼降低曝險。"
    else:
        rating = "STRONG_SELL"
        rating_label = "強力賣出 / 停損 (Strong Sell)"
        badge_class = "badge-strong-sell"
        action_plan = "空頭反壓沉重並跌破關鍵防守，建議嚴格執行紀律停損或反手避險！"

    # 計算實戰精準操作點位
    # 建議進場點 (Suggested Entry)
    if final_score >= 65:
        entry_price = round(min(p, max(sma5, p * 0.99)), 1)
    elif final_score <= 40:
        entry_price = round(sup, 1)
    else:
        entry_price = round(p, 1)

    # 紀律停損價 (Stop-Loss)
    stop_loss_by_sup = round(sup * 0.985, 1)
    stop_loss_by_pct = round(entry_price * 0.945, 1)
    stop_loss_price = round(max(stop_loss_by_pct, stop_loss_by_sup if stop_loss_by_sup < entry_price else entry_price * 0.94), 1)

    # 目標停利價 (Take-Profit Target)
    target_by_res = round(res * 1.01, 1)
    target_by_pct = round(entry_price * 1.12, 1)
    if dcf_data and dcf_data.get("available") and dcf_data.get("fair_value", 0) > entry_price:
        target_price = round(dcf_data["fair_value"], 1)
    else:
        target_price = round(max(target_by_res, target_by_pct), 1)

    # 風險報酬比 (Risk/Reward Ratio)
    potential_gain = max(0.1, target_price - entry_price)
    potential_loss = max(0.1, entry_price - stop_loss_price)
    rr_ratio = round(potential_gain / potential_loss, 1)

    return {
        "available": True,
        "score": final_score,
        "rating": rating,
        "rating_label": rating_label,
        "badge_class": badge_class,
        "action_plan": action_plan,
        "current_price": p,
        "suggested_entry": entry_price,
        "stop_loss": stop_loss_price,
        "take_profit": target_price,
        "risk_reward_ratio": f"1 : {rr_ratio}",
        "potential_gain_pct": round(((target_price - entry_price) / entry_price) * 100, 1),
        "potential_loss_pct": round(((stop_loss_price - entry_price) / entry_price) * 100, 1),
        "factors": {
            "trend": trend_score,
            "momentum": momentum_score,
            "macd": macd_score,
            "valuation": valuation_score
        },
        "reasons": reasons[:4]
    }


# ==========================================
# 6. 全市場每日 AI 多空選股雷達 (Market Radar)
# ==========================================

def get_market_radar() -> dict:
    """
    全市場每日 AI 多空選股雷達：
    掃描核心台股標的，產出【今日推薦買入 Top 5】與【今日賣出/避險警戒 Top 5】。
    """
    HOT_SYMBOLS = [
        ("2330", "台積電", "TWSE"),
        ("2454", "聯發科", "TWSE"),
        ("2603", "長榮", "TWSE"),
        ("8299", "群聯", "TPEx"),
        ("2317", "鴻海", "TWSE"),
        ("2382", "廣達", "TWSE"),
        ("3231", "緯創", "TWSE"),
        ("2492", "華新科", "TWSE"),
        ("2618", "長榮航", "TWSE"),
        ("2881", "富邦金", "TWSE"),
        ("2882", "國泰金", "TWSE"),
        ("2308", "台達電", "TWSE"),
        ("3008", "大立光", "TWSE"),
        ("2379", "瑞昱", "TWSE"),
        ("6446", "藥華藥", "TWSE")
    ]

    import yfinance as yf
    from concurrent.futures import ThreadPoolExecutor

    candidates = []

    def fetch_candidate(item):
        code, name, mkt = item
        sym = f"{code}.TWO" if mkt == "TPEx" else f"{code}.TW"
        try:
            t = yf.Ticker(sym)
            df = t.history(period="3mo")
            if (df.empty or len(df) < 15) and sym.endswith(".TW"):
                alt_sym = f"{code}.TWO"
                df = yf.Ticker(alt_sym).history(period="3mo")
            elif (df.empty or len(df) < 15) and sym.endswith(".TWO"):
                alt_sym = f"{code}.TW"
                df = yf.Ticker(alt_sym).history(period="3mo")

            if not df.empty and len(df) >= 15:
                dec = evaluate_stock_decision(df)
                return {
                    "code": code,
                    "name": name,
                    "market": mkt,
                    "price": dec["current_price"],
                    "score": dec["score"],
                    "rating": dec["rating"],
                    "rating_label": dec["rating_label"],
                    "badge_class": dec["badge_class"],
                    "action_plan": dec["action_plan"],
                    "entry": dec["suggested_entry"],
                    "target": dec["take_profit"],
                    "stop_loss": dec["stop_loss"],
                    "rr_ratio": dec["risk_reward_ratio"],
                    "potential_gain_pct": dec["potential_gain_pct"],
                    "potential_loss_pct": dec["potential_loss_pct"],
                    "reason": dec["reasons"][0] if dec["reasons"] else "指標量化演算完成"
                }
        except Exception as e:
            print(f"Error evaluating radar for {code}: {e}")
        return None

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(fetch_candidate, HOT_SYMBOLS))

    candidates = [r for r in results if r is not None]

    # 排序：按分數由高到低
    candidates.sort(key=lambda x: x["score"], reverse=True)
    buy_picks = candidates[:5]
    sell_alerts = sorted(candidates[-5:], key=lambda x: x["score"])

    return {
        "success": True,
        "buy_picks": buy_picks,
        "sell_alerts": sell_alerts,
        "total_scanned": len(candidates),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }

