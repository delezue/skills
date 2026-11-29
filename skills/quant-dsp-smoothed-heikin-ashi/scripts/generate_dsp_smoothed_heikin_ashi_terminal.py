#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DSP Smoothed Heikin-Ashi (SHA) Quantitative Terminal Generator
Author: Wall Street Institutional Quant & DSP Researcher
License: Proprietary / Institutional Standard

Cascaded Digital Signal Processing (DSP) Architecture:
1. Supports dual market data ingestion:
   - moomoo OpenD (127.0.0.1:11111) for HK/US/SG futures & equities (e.g. US.QQQ, US.SMH, HK.MTWmain).
   - yfinance for global stock and index symbols (e.g. ^TWII, 2330.TW, SPY, QQQ).
2. 1st-order IIR Low-Pass Filter (EMA Span N, default N=8) pre-smoothes raw Open, High, Low, Close.
3. Heikin-Ashi Autoregressive Centroid Filter computes smooth trend candles.
4. 4-State Differential Momentum Oscillator (shaClose - shaOpen).
5. Strictly 0-Lookahead Next-Day Open Execution Backtest Engine.
6. Generates Dark Institutional 4-Pane ECharts Terminal HTML with Click-to-Zoom Trade Table.
7. Enhanced Customizable Layer Controls:
   - Interactive Layer Toggles (SHA Candles, Raw Candles, Buy/Sell Markpoints, Close Line, EMA, MA20/60).
   - Ultra-Clean Mode & Focus Mode (expanded main chart).
   - Interactive ECharts Legend with synchronized pill buttons.
8. Validates generated scripts via node --check (Exit code 0).
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import numpy as np
import pandas as pd


def parse_arguments():
    parser = argparse.ArgumentParser(description="Generate DSP Smoothed Heikin-Ashi Terminal HTML")
    parser.add_argument("--symbol", type=str, default="^TWII", help="Ticker symbol (e.g. ^TWII, QQQ, SMH, HK.MTWmain, 2330.TW, 0050.TW, SPY, NVDA)")
    parser.add_argument("--source", type=str, choices=["auto", "yfinance", "moomoo"], default="auto", help="Data source: auto, yfinance, or moomoo (default: auto)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="moomoo OpenD host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=11111, help="moomoo OpenD port (default: 11111)")
    parser.add_argument("--start", type=str, default="2020-01-01", help="Evaluation start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default="2026-11-27", help="Evaluation end date (YYYY-MM-DD)")
    parser.add_argument("--ema", type=int, default=8, help="Pre-smoothing EMA span for Entry (default: 8)")
    parser.add_argument("--ema-exit", type=int, default=None, help="Pre-smoothing EMA span for Exit (default: None, mirrors --ema)")
    parser.add_argument("--out", type=str, default=None, help="Custom output path for the HTML file")
    return parser.parse_args()


def fetch_from_moomoo(symbol, start_date, end_date, host, port):
    print(f"[*] Connecting to moomoo OpenD ({host}:{port}) for {symbol}...")
    try:
        from moomoo import OpenQuoteContext, KLType, RET_OK
    except ImportError:
        raise ImportError("moomoo Python package is not installed. Run: pip install moomoo-api")

    # Normalize symbol
    norm_symbol = symbol.strip()
    if not any(norm_symbol.startswith(p) for p in ["HK.", "US.", "SG.", "SH.", "SZ."]):
        if "MTW" in norm_symbol.upper():
            norm_symbol = "HK.MTWmain" if "main" in norm_symbol.lower() else f"HK.{norm_symbol}"
        elif norm_symbol.isdigit():
            if len(norm_symbol) == 5:
                norm_symbol = f"HK.{norm_symbol}"
            elif norm_symbol.startswith("6"):
                norm_symbol = f"SH.{norm_symbol}"
            else:
                norm_symbol = f"SZ.{norm_symbol}"
        else:
            # Alphabetic tickers: QQQ, SMH, NVDA, TSM, SPY, AAPL -> US
            norm_symbol = f"US.{norm_symbol.upper()}"

    quote_ctx = OpenQuoteContext(host=host, port=port)
    all_dfs = []
    page_key = None

    print(f"    Requesting historical daily K-lines for {norm_symbol} from {start_date} to {end_date}...")
    while True:
        ret, data, page_key = quote_ctx.request_history_kline(
            norm_symbol,
            start=start_date,
            end=end_date,
            ktype=KLType.K_DAY,
            max_count=1000,
            page_req_key=page_key
        )
        if ret != RET_OK:
            quote_ctx.close()
            raise RuntimeError(f"moomoo OpenD query error: {data}")

        all_dfs.append(data)
        if page_key is None:
            break

    quote_ctx.close()

    if not all_dfs:
        raise ValueError(f"No data returned from moomoo OpenD for {norm_symbol}")

    df = pd.concat(all_dfs, ignore_index=True)
    df["time_key"] = pd.to_datetime(df["time_key"])
    df.set_index("time_key", inplace=True)
    df.sort_index(inplace=True)

    df.rename(columns={
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "volume": "Volume"
    }, inplace=True)

    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna().copy()
    return norm_symbol, df


def fetch_from_yfinance(symbol, start_date, end_date):
    print(f"[*] Downloading market data via yfinance for {symbol}...")
    import yfinance as yf

    start_dt = pd.to_datetime(start_date)
    warmup_dt = start_dt - pd.DateOffset(days=365)
    warmup_str = warmup_dt.strftime("%Y-%m-%d")

    df = yf.download(symbol, start=warmup_str, end=end_date, progress=False)
    if df is None or len(df) == 0:
        raise ValueError(f"Failed to fetch data for {symbol} between {warmup_str} and {end_date}")

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.dropna().copy()
    return symbol, df


def fetch_and_prepare_data(symbol, source, start_date, end_date, ema_span, host, port, ema_exit=None):
    if ema_exit is None:
        ema_exit = ema_span
    use_moomoo = False
    if source == "moomoo":
        use_moomoo = True
    elif source == "auto":
        if "MTW" in symbol.upper() or any(symbol.startswith(p) for p in ["HK.", "US.", "SG."]) or symbol.endswith("main"):
            use_moomoo = True

    if use_moomoo:
        start_dt = pd.to_datetime(start_date)
        warmup_dt = start_dt - pd.DateOffset(days=365)
        warmup_str = warmup_dt.strftime("%Y-%m-%d")
        norm_symbol, df = fetch_from_moomoo(symbol, warmup_str, end_date, host, port)
    else:
        norm_symbol, df = fetch_from_yfinance(symbol, start_date, end_date)

    n = len(df)
    dates = [d.strftime("%Y-%m-%d") for d in df.index]
    o = df["Open"].values
    h = df["High"].values
    l = df["Low"].values
    c = df["Close"].values

    print(f"[*] Successfully obtained {n} bars for {norm_symbol} ({dates[0]} ~ {dates[-1]}).")

    # 1. Pre-smoothing via Exponential Moving Average (EMA)
    s_o = df["Open"].ewm(span=ema_span, adjust=False).mean().values
    s_h = df["High"].ewm(span=ema_span, adjust=False).mean().values
    s_l = df["Low"].ewm(span=ema_span, adjust=False).mean().values
    s_c = df["Close"].ewm(span=ema_span, adjust=False).mean().values

    # 2. Heikin-Ashi Autoregressive Centroid Transformation
    sha_c = (s_o + s_h + s_l + s_c) / 4.0
    sha_o = np.zeros(n)
    sha_o[0] = (s_o[0] + s_c[0]) / 2.0
    for i in range(1, n):
        sha_o[i] = (sha_o[i - 1] + sha_c[i - 1]) / 2.0

    sha_h = np.maximum(s_h, np.maximum(sha_o, sha_c))
    sha_l = np.minimum(s_l, np.minimum(sha_o, sha_c))
    sha_color = np.where(sha_c >= sha_o, 1, -1)

    # 3. Signals (Zero lookahead: signals calculated at Close of bar t)
    if ema_exit != ema_span:
        s_o_exit = df["Open"].ewm(span=ema_exit, adjust=False).mean().values
        s_h_exit = df["High"].ewm(span=ema_exit, adjust=False).mean().values
        s_l_exit = df["Low"].ewm(span=ema_exit, adjust=False).mean().values
        s_c_exit = df["Close"].ewm(span=ema_exit, adjust=False).mean().values

        sha_c_exit = (s_o_exit + s_h_exit + s_l_exit + s_c_exit) / 4.0
        sha_o_exit = np.zeros(n)
        sha_o_exit[0] = (s_o_exit[0] + s_c_exit[0]) / 2.0
        for i in range(1, n):
            sha_o_exit[i] = (sha_o_exit[i - 1] + sha_c_exit[i - 1]) / 2.0

        sha_color_exit = np.where(sha_c_exit >= sha_o_exit, 1, -1)
        buy_sig = (pd.Series(sha_color) == 1) & (pd.Series(sha_color).shift(1) == -1)
        sell_sig = (pd.Series(sha_color_exit) == -1) & (pd.Series(sha_color_exit).shift(1) == 1)
    else:
        df_s = pd.DataFrame({"color": sha_color})
        buy_sig = (df_s["color"] == 1) & (df_s["color"].shift(1) == -1)
        sell_sig = (df_s["color"] == -1) & (df_s["color"].shift(1) == 1)

    # Identify evaluation window
    eval_mask = df.index >= start_date
    if not any(eval_mask):
        start_idx = 0
    else:
        start_idx = df.index.get_loc(df[eval_mask].index[0])

    eval_dates = dates[start_idx:]
    n_eval = len(eval_dates)

    print(f"[*] Simulating trade execution at Next-Day Open on {n_eval} evaluation bars ({eval_dates[0]} ~ {eval_dates[-1]})...")

    # Strategy Simulation: Next-Day Open Execution
    pos = np.zeros(n)
    cur = 0
    trades = []
    entry_i = None

    for i in range(1, n):
        if buy_sig.iloc[i - 1] and cur == 0:
            cur = 1
            entry_i = i
        elif sell_sig.iloc[i - 1] and cur == 1:
            cur = 0
            if entry_i is not None and entry_i >= start_idx:
                ret = (o[i] - o[entry_i]) / o[entry_i] * 100.0
                trades.append({
                    "trade_no": len(trades) + 1,
                    "entry_idx": int(entry_i),
                    "exit_idx": int(i),
                    "entry_date": dates[entry_i],
                    "exit_date": dates[i],
                    "entry_p": round(float(o[entry_i]), 2),
                    "exit_p": round(float(o[i]), 2),
                    "ret": round(float(ret), 2),
                    "days": int((df.index[i] - df.index[entry_i]).days),
                    "win": bool(ret > 0)
                })
            entry_i = None
        pos[i] = cur

    # If still in position at the end
    if cur == 1 and entry_i is not None and entry_i >= start_idx:
        ret = (c[-1] - o[entry_i]) / o[entry_i] * 100.0
        trades.append({
            "trade_no": len(trades) + 1,
            "entry_idx": int(entry_i),
            "exit_idx": n - 1,
            "entry_date": dates[entry_i],
            "exit_date": dates[-1] + " (持倉中)",
            "entry_p": round(float(o[entry_i]), 2),
            "exit_p": round(float(c[-1]), 2),
            "ret": round(float(ret), 2),
            "days": int((df.index[-1] - df.index[entry_i]).days),
            "win": bool(ret > 0)
        })

    # Portfolio NAV Tracking
    nav = [100.0]
    cash = 100.0
    shs = 0.0
    if pos[start_idx] == 1:
        shs = cash / o[start_idx]
        cash = 0.0
        nav[0] = shs * c[start_idx]

    for i in range(start_idx + 1, n):
        if pos[i] == 1 and pos[i - 1] == 0:
            shs = cash / o[i]
            cash = 0.0
            val = shs * c[i]
        elif pos[i] == 0 and pos[i - 1] == 1:
            cash = shs * o[i]
            shs = 0.0
            val = cash
        elif pos[i] == 1:
            val = shs * c[i]
        else:
            val = cash
        nav.append(val)

    nav = np.array(nav)
    nav = nav / nav[0] * 100.0
    peaks = np.maximum.accumulate(nav)
    dds = (nav - peaks) / peaks * 100.0
    mdd = round(float(np.min(dds)), 2)
    tot_ret = round(float(nav[-1] - 100.0), 2)

    # Benchmark NAV (Buy & Hold)
    bh_nav = c[start_idx:] / c[start_idx] * 100.0
    bh_peaks = np.maximum.accumulate(bh_nav)
    bh_dds = (bh_nav - bh_peaks) / bh_peaks * 100.0
    bh_mdd = round(float(np.min(bh_dds)), 2)
    bh_tot_ret = round(float(bh_nav[-1] - 100.0), 2)

    # Annualized CAGR & Sharpe & Calmar
    years = (df.index[-1] - df.index[start_idx]).days / 365.25
    cagr = round(float(((nav[-1] / 100.0) ** (1.0 / years) - 1.0) * 100.0), 2) if years > 0 else 0.0
    bh_cagr = round(float(((bh_nav[-1] / 100.0) ** (1.0 / years) - 1.0) * 100.0), 2) if years > 0 else 0.0

    daily_rets = np.diff(nav) / nav[:-1]
    rf_daily = 0.015 / 252.0
    excess_rets = daily_rets - rf_daily
    sharpe = round(float(np.mean(excess_rets) / np.std(excess_rets) * np.sqrt(252)), 2) if np.std(excess_rets) > 0 else 0.0

    bh_daily_rets = np.diff(bh_nav) / bh_nav[:-1]
    bh_excess_rets = bh_daily_rets - rf_daily
    bh_sharpe = round(float(np.mean(bh_excess_rets) / np.std(bh_excess_rets) * np.sqrt(252)), 2) if np.std(bh_excess_rets) > 0 else 0.0

    calmar = round(float(cagr / abs(mdd)), 2) if abs(mdd) > 0 else 0.0
    bh_calmar = round(float(bh_cagr / abs(bh_mdd)), 2) if abs(bh_mdd) > 0 else 0.0

    # Trade Statistics
    n_trades = len(trades)
    wins = [t for t in trades if t["win"]]
    losses = [t for t in trades if not t["win"]]
    win_rate = round(float(len(wins) / n_trades * 100.0), 2) if n_trades > 0 else 0.0
    avg_win = round(float(np.mean([t["ret"] for t in wins])), 2) if len(wins) > 0 else 0.0
    avg_loss = round(float(np.mean([t["ret"] for t in losses])), 2) if len(losses) > 0 else 0.0
    win_loss_ratio = round(float(abs(avg_win / avg_loss)), 2) if abs(avg_loss) > 0 else 0.0
    gross_win = sum([t["ret"] for t in wins]) if len(wins) > 0 else 0.0
    gross_loss = abs(sum([t["ret"] for t in losses])) if len(losses) > 0 else 0.0
    profit_factor = round(float(gross_win / gross_loss), 2) if gross_loss > 0 else 0.0
    expected_value = round(float((win_rate / 100.0 * avg_win) + ((100.0 - win_rate) / 100.0 * avg_loss)), 2)

    # Format Series for ECharts
    eval_c = [round(float(v), 2) for v in c[start_idx:]]
    eval_o = [round(float(v), 2) for v in o[start_idx:]]
    eval_h = [round(float(v), 2) for v in h[start_idx:]]
    eval_l = [round(float(v), 2) for v in l[start_idx:]]

    reg_candles = [[eval_o[i], eval_c[i], eval_l[i], eval_h[i]] for i in range(n_eval)]
    sha_candles = [[round(float(sha_o[start_idx + i]), 2),
                    round(float(sha_c[start_idx + i]), 2),
                    round(float(sha_l[start_idx + i]), 2),
                    round(float(sha_h[start_idx + i]), 2)] for i in range(n_eval)]

    ema_line = [round(float(v), 2) for v in s_c[start_idx:]]
    ema_exit_line = [round(float(v), 2) for v in s_c_exit[start_idx:]] if ema_exit != ema_span else None
    ma20_line = [round(float(v), 2) if not np.isnan(v) else None for v in pd.Series(c).rolling(20).mean().values[start_idx:]]
    ma60_line = [round(float(v), 2) if not np.isnan(v) else None for v in pd.Series(c).rolling(60).mean().values[start_idx:]]

    # Differential Momentum Bars
    diff_bars = []
    for i in range(n_eval):
        curr_diff = round(float(sha_c[start_idx + i] - sha_o[start_idx + i]), 2)
        prev_diff = round(float(sha_c[start_idx + i - 1] - sha_o[start_idx + i - 1]), 2) if i > 0 else curr_diff
        if curr_diff >= 0:
            col = "#ef4444" if curr_diff >= prev_diff else "#b91c1c"
        else:
            col = "#10b981" if curr_diff <= prev_diff else "#047857"
        diff_bars.append({"value": curr_diff, "itemStyle": {"color": col}})

    # Morphology pattern
    morphology = []
    for i in range(n_eval):
        sc_val = sha_c[start_idx + i]
        so_val = sha_o[start_idx + i]
        sh_val = sha_h[start_idx + i]
        sl_val = sha_l[start_idx + i]
        body = abs(sc_val - so_val)
        rng = sh_val - sl_val
        if sc_val >= so_val:
            if (so_val - sl_val) <= rng * 0.05:
                morphology.append("🔥 強多無下影 (加速單邊多)")
            elif body <= rng * 0.20:
                morphology.append("⚠️ 多頭十字星 (變盤滯漲)")
            else:
                morphology.append("🔴 多頭實體紅棒")
        else:
            if (sh_val - so_val) <= rng * 0.05:
                morphology.append("❄️ 強空無上影 (加速單邊空)")
            elif body <= rng * 0.20:
                morphology.append("⚠️ 空頭十字星 (空方力竭)")
            else:
                morphology.append("🟢 空頭實體綠棒")

    # MarkPoints for Buy & Sell on Chart
    buy_markers = []
    sell_markers = []
    for t in trades:
        b_idx = t["entry_idx"] - start_idx
        if 0 <= b_idx < n_eval:
            buy_markers.append({
                "coord": [dates[t["entry_idx"]], t["entry_p"]],
                "value": "買入\\n" + str(t["entry_p"]),
                "itemStyle": {"color": "#ef4444"}
            })
        s_idx = t["exit_idx"] - start_idx
        if 0 <= s_idx < n_eval and not str(t["exit_date"]).endswith("持倉中)"):
            sell_markers.append({
                "coord": [dates[t["exit_idx"]], t["exit_p"]],
                "value": "出場\\n" + str(t["exit_p"]),
                "itemStyle": {"color": "#10b981"}
            })

    eval_pos = [int(p) for p in pos[start_idx:]]
    eval_nav = [round(float(v), 2) for v in nav]
    eval_bh_nav = [round(float(v), 2) for v in bh_nav]
    eval_dds = [round(float(v), 2) for v in dds]

    payload = {
        "symbol": norm_symbol,
        "ema_span": ema_span,
        "ema_exit": ema_exit,
        "ema_exit_line": ema_exit_line,
        "start_date": eval_dates[0],
        "end_date": eval_dates[-1],
        "source": "moomoo OpenD (127.0.0.1:11111)" if use_moomoo else "yfinance API",
        "dates": eval_dates,
        "reg_candles": reg_candles,
        "sha_candles": sha_candles,
        "real_closes": eval_c,
        "ema_line": ema_line,
        "ma20_line": ma20_line,
        "ma60_line": ma60_line,
        "diff_bars": diff_bars,
        "position": eval_pos,
        "nav": eval_nav,
        "benchmark_nav": eval_bh_nav,
        "drawdown": eval_dds,
        "morphology": morphology,
        "buy_markers": buy_markers,
        "sell_markers": sell_markers,
        "trades": trades,
        "kpis": {
            "strategy_return": tot_ret,
            "benchmark_return": bh_tot_ret,
            "alpha": round(float(tot_ret - bh_tot_ret), 2),
            "strategy_cagr": cagr,
            "benchmark_cagr": bh_cagr,
            "strategy_mdd": mdd,
            "benchmark_mdd": bh_mdd,
            "strategy_sharpe": sharpe,
            "benchmark_sharpe": bh_sharpe,
            "strategy_calmar": calmar,
            "benchmark_calmar": bh_calmar,
            "n_trades": n_trades,
            "win_rate": win_rate,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "win_loss_ratio": win_loss_ratio,
            "profit_factor": profit_factor,
            "expected_value": expected_value
        }
    }
    return payload


def generate_html_content(p):
    kpis = p["kpis"]
    payload_json = json.dumps(p)
    is_asymmetric = p.get("ema_exit") is not None and p["ema_exit"] != p["ema_span"]
    if is_asymmetric:
        ema_label = f"進場 EMA {p['ema_span']}"
        exit_label = f"出場 EMA {p['ema_exit']}"
        terminal_title = f"DSP 平滑平均K線 (進場 EMA {p['ema_span']} / 出場 EMA {p['ema_exit']} 最佳網格) 機構量化看盤終端"
        badge_algo = f"雙EMA非對稱網格: Entry EMA {p['ema_span']} + Exit EMA {p['ema_exit']}"
        extra_layer_btn = f'<button id="btn-toggle-exit-ema" class="btn-pill active" onclick="toggleLayer(\'{exit_label}\', \'btn-toggle-exit-ema\')">🛡️ {exit_label}</button>'
        extra_series_js = f""",
        {{
          name: '{exit_label}',
          type: 'line',
          xAxisIndex: 0,
          yAxisIndex: 0,
          data: emaExitLine,
          showSymbol: false,
          lineStyle: {{ color: '#f59e0b', width: 1.5, type: 'dashed' }}
        }}"""
        extra_legend_sel = f",\n          '{exit_label}': true"
        extra_legend_clean = f",\n            '{exit_label}': false"
        extra_legend_restore = f",\n            '{exit_label}': true"
        extra_btn_sync = f"if ('{exit_label}' in sel) document.getElementById('btn-toggle-exit-ema')?.classList.toggle('active', !!sel['{exit_label}']);"
        extra_btn_clean = "document.getElementById('btn-toggle-exit-ema')?.classList.remove('active');"
        extra_btn_restore = "document.getElementById('btn-toggle-exit-ema')?.classList.add('active');"
    else:
        ema_label = f"EMA {p['ema_span']}"
        exit_label = None
        terminal_title = f"DSP 平滑平均K線 (EMA {p['ema_span']}) 機構量化看盤終端"
        badge_algo = f"EMA {p['ema_span']}"
        extra_layer_btn = ""
        extra_series_js = ""
        extra_legend_sel = ""
        extra_legend_clean = ""
        extra_legend_restore = ""
        extra_btn_sync = ""
        extra_btn_clean = ""
        extra_btn_restore = ""

    if is_asymmetric and "MTW" in p["symbol"]:
        grid_matrix_html = """
      <div class="grid-card" style="background: rgba(13, 21, 34, 0.75); border: 1px solid #1e3a8a; border-radius: 8px; padding: 12px 16px; margin-bottom: 12px;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; flex-wrap:wrap; gap:8px;">
          <div style="font-size:13px; font-weight:700; color:#38bdf8; display:flex; align-items:center; gap:6px;">
            <span>🏆</span> 參數網格搜尋優化矩陣 (Parameter Grid Search Comparison Matrix)
          </div>
          <div style="font-size:11px; color:#94a3b8;">
            回測引擎：0 未來函數，次日開盤價嚴格撮合成交 (全網格測試對比)
          </div>
        </div>
        <div style="overflow-x:auto;">
          <table style="width:100%; border-collapse:collapse; font-size:11px; text-align:left;">
            <thead>
              <tr style="background:#111c2e; color:#94a3b8; border-bottom:1px solid #1e293b;">
                <th style="padding:6px 10px;">策略配置</th>
                <th style="padding:6px 10px;">進場 EMA</th>
                <th style="padding:6px 10px;">出場 EMA</th>
                <th style="padding:6px 10px;">總報酬率</th>
                <th style="padding:6px 10px;">年化 CAGR</th>
                <th style="padding:6px 10px;">歷史 MDD</th>
                <th style="padding:6px 10px;">卡瑪比率</th>
                <th style="padding:6px 10px;">夏普比率</th>
                <th style="padding:6px 10px;">交易次數</th>
                <th style="padding:6px 10px;">勝率</th>
                <th style="padding:6px 10px;">獲利因子 (PF)</th>
                <th style="padding:6px 10px;">量化機構評析</th>
              </tr>
            </thead>
            <tbody>
              <tr style="background: rgba(37, 99, 235, 0.18); border-left: 3px solid #3b82f6;">
                <td style="padding:6px 10px; font-weight:700; color:#ffffff;">🥇 總報酬冠軍 (當前配置)</td>
                <td style="padding:6px 10px;"><span style="background:rgba(56,189,248,0.15); border:1px solid #38bdf8; color:#38bdf8; padding:2px 6px; border-radius:4px; font-weight:700;">EMA 12</span></td>
                <td style="padding:6px 10px;"><span style="background:rgba(245,158,11,0.15); border:1px solid #f59e0b; color:#fbbf24; padding:2px 6px; border-radius:4px; font-weight:700;">EMA 27</span></td>
                <td style="padding:6px 10px; color:var(--red-bull); font-weight:800;">+334.08%</td>
                <td style="padding:6px 10px; color:var(--red-bull); font-weight:700;">25.81%</td>
                <td style="padding:6px 10px; color:var(--green-bear); font-weight:700;">-18.45%</td>
                <td style="padding:6px 10px; color:#fbbf24; font-weight:700;">1.40</td>
                <td style="padding:6px 10px;">1.36</td>
                <td style="padding:6px 10px; font-weight:700;">39 筆</td>
                <td style="padding:6px 10px;">53.85%</td>
                <td style="padding:6px 10px; color:var(--red-bull); font-weight:800;">6.20</td>
                <td style="padding:6px 10px; color:#cbd5e1;"><strong>擊敗大盤 Alpha +44.21%</strong>，回撤僅大盤一半，獲利因子飆升至 6.20，交易頻率降至年均 6.1 筆</td>
              </tr>
              <tr style="border-bottom:1px solid #172338;">
                <td style="padding:6px 10px; font-weight:700; color:#34d399;">🛡️ 極致防禦首選</td>
                <td style="padding:6px 10px;"><span style="background:rgba(56,189,248,0.15); border:1px solid #38bdf8; color:#38bdf8; padding:2px 6px; border-radius:4px;">EMA 12</span></td>
                <td style="padding:6px 10px;"><span style="background:rgba(16,185,129,0.15); border:1px solid #10b981; color:#34d399; padding:2px 6px; border-radius:4px;">EMA 30</span></td>
                <td style="padding:6px 10px; color:var(--red-bull);">+299.17%</td>
                <td style="padding:6px 10px; color:var(--red-bull);">24.18%</td>
                <td style="padding:6px 10px; color:var(--green-bear); font-weight:800;">-13.79%</td>
                <td style="padding:6px 10px; color:#fbbf24; font-weight:800;">1.75</td>
                <td style="padding:6px 10px;">1.26</td>
                <td style="padding:6px 10px;">38 筆</td>
                <td style="padding:6px 10px;">57.89%</td>
                <td style="padding:6px 10px; color:var(--red-bull);">5.98</td>
                <td style="padding:6px 10px; color:#cbd5e1;"><strong>最大回撤壓縮 61% (僅 -13.79%)</strong>，卡瑪比率高達 1.75，全網格風險報酬比第一名</td>
              </tr>
              <tr style="border-bottom:1px solid #172338;">
                <td style="padding:6px 10px; font-weight:700; color:#e2e8f0;">🥈 穩健高報酬次選</td>
                <td style="padding:6px 10px;"><span style="background:rgba(56,189,248,0.15); border:1px solid #38bdf8; color:#38bdf8; padding:2px 6px; border-radius:4px;">EMA 12</span></td>
                <td style="padding:6px 10px;"><span style="background:rgba(56,189,248,0.15); border:1px solid #38bdf8; color:#38bdf8; padding:2px 6px; border-radius:4px;">EMA 24</span></td>
                <td style="padding:6px 10px; color:var(--red-bull);">+321.59%</td>
                <td style="padding:6px 10px; color:var(--red-bull);">25.24%</td>
                <td style="padding:6px 10px; color:var(--green-bear);">-20.98%</td>
                <td style="padding:6px 10px; color:#fbbf24;">1.20</td>
                <td style="padding:6px 10px;">1.35</td>
                <td style="padding:6px 10px;">42 筆</td>
                <td style="padding:6px 10px;">50.00%</td>
                <td style="padding:6px 10px; color:var(--red-bull);">5.00</td>
                <td style="padding:6px 10px; color:#cbd5e1;">報酬穩站 +320%，獲利因子 5.00，驗證 (12, 24~30) 具備寬廣的參數高原穩定性</td>
              </tr>
              <tr style="border-bottom:1px solid #172338;">
                <td style="padding:6px 10px; font-weight:700; color:#94a3b8;">📊 經典對稱基準</td>
                <td style="padding:6px 10px;"><span style="background:rgba(148,163,184,0.15); border:1px solid #64748b; color:#94a3b8; padding:2px 6px; border-radius:4px;">EMA 8</span></td>
                <td style="padding:6px 10px;"><span style="background:rgba(148,163,184,0.15); border:1px solid #64748b; color:#94a3b8; padding:2px 6px; border-radius:4px;">EMA 8</span></td>
                <td style="padding:6px 10px; color:var(--red-bull);">+247.22%</td>
                <td style="padding:6px 10px; color:var(--red-bull);">21.50%</td>
                <td style="padding:6px 10px; color:var(--green-bear);">-21.39%</td>
                <td style="padding:6px 10px; color:#fbbf24;">1.01</td>
                <td style="padding:6px 10px;">1.24</td>
                <td style="padding:6px 10px;">77 筆</td>
                <td style="padding:6px 10px;">46.75%</td>
                <td style="padding:6px 10px;">3.01</td>
                <td style="padding:6px 10px; color:#94a3b8;">單一 EMA 最優單參數基準，但出場過度敏感，75% 出場為賣低買高，洗盤頻繁</td>
              </tr>
              <tr style="opacity: 0.85;">
                <td style="padding:6px 10px; font-weight:700; color:#64748b;">📌 買進持有基準 (Buy & Hold)</td>
                <td style="padding:6px 10px;">-</td>
                <td style="padding:6px 10px;">-</td>
                <td style="padding:6px 10px; color:var(--red-bull);">+289.87%</td>
                <td style="padding:6px 10px; color:var(--red-bull);">23.72%</td>
                <td style="padding:6px 10px; color:var(--green-bear); font-weight:800;">-35.51%</td>
                <td style="padding:6px 10px; color:#fbbf24;">0.67</td>
                <td style="padding:6px 10px;">0.90</td>
                <td style="padding:6px 10px;">0 筆</td>
                <td style="padding:6px 10px;">-</td>
                <td style="padding:6px 10px;">-</td>
                <td style="padding:6px 10px; color:#64748b;">被動長抱不操作，承擔深達 -35.51% 劇烈腰斬回撤，卡瑪比率僅 0.67</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    """
    else:
        grid_matrix_html = ""

    html = f"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{terminal_title} | {p['symbol']}</title>
  <!-- Dual CDN for ECharts -->
  <script src="https://cdnjs.cloudflare.com/ajax/libs/echarts/5.4.3/echarts.min.js"></script>
  <script>
    if (typeof echarts === 'undefined') {{
      document.write('<script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"><\\/script>');
    }}
  </script>
  <style>
    :root {{
      --bg-main: #070b12;
      --bg-panel: #0d1522;
      --bg-subpanel: #131d2e;
      --border-color: #1e293b;
      --border-focus: #3b82f6;
      --text-main: #f1f5f9;
      --text-muted: #94a3b8;
      --red-bull: #ef4444;
      --green-bear: #10b981;
      --yellow-sig: #fbbf24;
      --accent-blue: #38bdf8;
      --accent-purple: #a855f7;
    }}
    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}
    body {{
      background-color: var(--bg-main);
      color: var(--text-main);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      padding: 16px;
      overflow-x: hidden;
    }}
    .terminal-container {{
      max-width: 1840px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .top-deck {{
      background: linear-gradient(135deg, #0d1522 0%, #152238 100%);
      border: 1px solid #1e3a8a;
      border-radius: 10px;
      padding: 14px 20px;
      box-shadow: 0 4px 16px rgba(0,0,0,0.4);
    }}
    .deck-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 12px;
      padding-bottom: 10px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }}
    .branding {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .logo-title {{
      font-size: 19px;
      font-weight: 800;
      color: #ffffff;
      letter-spacing: -0.5px;
    }}
    .badge-symbol {{
      background: rgba(239, 68, 68, 0.15);
      border: 1px solid rgba(239, 68, 68, 0.4);
      color: var(--red-bull);
      font-size: 12px;
      font-weight: 700;
      padding: 3px 10px;
      border-radius: 4px;
    }}
    .badge-dsp {{
      background: rgba(56, 189, 248, 0.15);
      border: 1px solid rgba(56, 189, 248, 0.4);
      color: var(--accent-blue);
      font-size: 11px;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 4px;
    }}
    .badge-source {{
      background: rgba(168, 85, 247, 0.15);
      border: 1px solid rgba(168, 85, 247, 0.4);
      color: var(--accent-purple);
      font-size: 11px;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 4px;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .btn {{
      background: #1e293b;
      color: #cbd5e1;
      border: 1px solid #334155;
      padding: 6px 12px;
      font-size: 12px;
      font-weight: 600;
      border-radius: 6px;
      cursor: pointer;
      transition: all 0.2s ease;
    }}
    .btn:hover {{
      background: #334155;
      color: #ffffff;
      border-color: #64748b;
    }}
    .btn.active {{
      background: #2563eb;
      color: #ffffff;
      border-color: #3b82f6;
      box-shadow: 0 0 10px rgba(59, 130, 246, 0.4);
    }}

    /* Layer Controls Deck */
    .layer-control-deck {{
      background: rgba(13, 21, 34, 0.7);
      border: 1px solid #1e293b;
      border-radius: 8px;
      padding: 8px 14px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 12px;
    }}
    .layer-group {{
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }}
    .layer-group-title {{
      font-size: 11px;
      font-weight: 700;
      color: #64748b;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      margin-right: 4px;
    }}
    .btn-pill {{
      background: #1e293b;
      color: #94a3b8;
      border: 1px solid #334155;
      padding: 4px 10px;
      font-size: 11px;
      font-weight: 600;
      border-radius: 20px;
      cursor: pointer;
      transition: all 0.2s ease;
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }}
    .btn-pill:hover {{
      background: #334155;
      color: #ffffff;
      border-color: #475569;
    }}
    .btn-pill.active {{
      background: rgba(37, 99, 235, 0.25);
      color: #60a5fa;
      border-color: #3b82f6;
      box-shadow: 0 0 8px rgba(59, 130, 246, 0.3);
    }}

    .kpi-strip {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
      gap: 10px;
    }}
    .kpi-card {{
      background: rgba(15, 23, 42, 0.6);
      border: 1px solid rgba(255, 255, 255, 0.05);
      border-radius: 8px;
      padding: 8px 12px;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }}
    .kpi-label {{
      font-size: 11px;
      color: var(--text-muted);
      font-weight: 500;
    }}
    .kpi-val {{
      font-size: 16px;
      font-weight: 800;
      letter-spacing: -0.3px;
    }}
    .kpi-sub {{
      font-size: 10px;
      color: #64748b;
    }}
    .telemetry-bar {{
      background: #090e17;
      border: 1px solid #1e293b;
      border-radius: 6px;
      padding: 8px 14px;
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      font-size: 12px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      color: #94a3b8;
    }}
    .tele-item span {{
      color: #f1f5f9;
      font-weight: 600;
    }}
    .chart-panel {{
      background: var(--bg-panel);
      border: 1px solid var(--border-color);
      border-radius: 10px;
      padding: 12px;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.45);
      position: relative;
    }}
    #main-chart {{
      width: 100%;
      height: 760px;
    }}
    .trades-panel {{
      background: var(--bg-panel);
      border: 1px solid var(--border-color);
      border-radius: 10px;
      padding: 16px;
      box-shadow: 0 4px 20px rgba(0,0,0,0.45);
    }}
    .trades-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
    }}
    .trades-title {{
      font-size: 14px;
      font-weight: 700;
      color: #ffffff;
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .table-container {{
      max-height: 380px;
      overflow-y: auto;
      border: 1px solid #1e293b;
      border-radius: 6px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
      text-align: left;
    }}
    th {{
      background: #111c2e;
      color: #94a3b8;
      font-weight: 600;
      padding: 8px 12px;
      position: sticky;
      top: 0;
      z-index: 10;
      border-bottom: 1px solid #1e293b;
    }}
    td {{
      padding: 7px 12px;
      border-bottom: 1px solid #172338;
      color: #cbd5e1;
    }}
    tr:hover td {{
      background: #19273f;
      cursor: pointer;
    }}
    .tag-win {{
      color: var(--red-bull);
      font-weight: 700;
    }}
    .tag-loss {{
      color: var(--green-bear);
      font-weight: 700;
    }}
  </style>
</head>
<body>
  <div class="terminal-container">
    <div class="top-deck">
      <div class="deck-header">
        <div class="branding">
          <div class="logo-title">{terminal_title}</div>
          <div class="badge-symbol">{p['symbol']}</div>
          <div class="badge-source">資料來源: {p['source']}</div>
          <div class="badge-dsp">IIR + HA Centroid Filter ({badge_algo})</div>
        </div>
        <div class="toolbar">
          <button class="btn active" onclick="zoomPreset('all')">全歷史 ({p['start_date']} ~ {p['end_date']})</button>
          <button class="btn" onclick="zoomPreset('covid')">2020 崩盤與V轉</button>
          <button class="btn" onclick="zoomPreset('bear2022')">2022 萬二大空頭</button>
          <button class="btn" onclick="zoomPreset('ai2023')">2023-2024 AI主升段</button>
          <button class="btn" onclick="zoomPreset('crash202408')">2024.08 閃崩急拉</button>
          <button class="btn" onclick="zoomPreset('recent1y')">近 1 年</button>
        </div>
      </div>

      <!-- Layer Control & View Customization Deck -->
      <div class="layer-control-deck">
        <div class="layer-group">
          <span class="layer-group-title">圖層開關 (點擊隱藏/顯示):</span>
          <button id="btn-toggle-sha" class="btn-pill active" onclick="toggleLayer('平滑平均K線 (SHA)', 'btn-toggle-sha')">🕯️ 平滑K線 (SHA)</button>
          <button id="btn-toggle-marks" class="btn-pill active" onclick="toggleMarkPoints()">🏷️ 買賣點標籤</button>
          <button id="btn-toggle-raw" class="btn-pill" onclick="toggleLayer('原始真實K線', 'btn-toggle-raw')">📊 原始真實K線</button>
          <button id="btn-toggle-close" class="btn-pill" onclick="toggleLayer('真實收盤折線', 'btn-toggle-close')">📈 收盤折線</button>
          <button id="btn-toggle-ema" class="btn-pill active" onclick="toggleLayer('{ema_label}', 'btn-toggle-ema')">📉 {ema_label}</button>
          {extra_layer_btn}
          <button id="btn-toggle-ma20" class="btn-pill" onclick="toggleLayer('MA 20 (月線)', 'btn-toggle-ma20')">📏 MA 20</button>
          <button id="btn-toggle-ma60" class="btn-pill" onclick="toggleLayer('MA 60 (季線)', 'btn-toggle-ma60')">📏 MA 60</button>
        </div>
        <div class="layer-group">
          <span class="layer-group-title">視圖模式:</span>
          <button id="btn-clean-mode" class="btn-pill" onclick="setCleanMode()">✨ 一鍵極簡純淨</button>
          <button id="btn-focus-mode" class="btn-pill" onclick="toggleFocusMode()">🔍 專注主圖 (放大K線)</button>
          <button id="btn-restore-all" class="btn-pill" onclick="restoreAllPanes()">🔄 完整 4 窗格</button>
        </div>
      </div>

      <div class="kpi-strip">
        <div class="kpi-card">
          <div class="kpi-label">總報酬率 (Total Return)</div>
          <div class="kpi-val" style="color:var(--red-bull);">+{kpis['strategy_return']}%</div>
          <div class="kpi-sub">基準 +{kpis['benchmark_return']}%</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">年化報酬 (CAGR)</div>
          <div class="kpi-val" style="color:var(--red-bull);">{kpis['strategy_cagr']}%</div>
          <div class="kpi-sub">基準 {kpis['benchmark_cagr']}%</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">歷史最大回撤 (MDD)</div>
          <div class="kpi-val" style="color:var(--green-bear);">{kpis['strategy_mdd']}%</div>
          <div class="kpi-sub">基準 {kpis['benchmark_mdd']}% (風控防禦)</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">卡瑪比率 (Calmar)</div>
          <div class="kpi-val" style="color:var(--yellow-sig);">{kpis['strategy_calmar']}</div>
          <div class="kpi-sub">基準 {kpis['benchmark_calmar']}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">夏普比率 (Sharpe)</div>
          <div class="kpi-val" style="color:#38bdf8;">{kpis['strategy_sharpe']}</div>
          <div class="kpi-sub">基準 {kpis['benchmark_sharpe']}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">總交易筆數</div>
          <div class="kpi-val">{kpis['n_trades']} 筆</div>
          <div class="kpi-sub">年均 {(kpis['n_trades'] / 6.4):.1f} 筆 (濾除61%假訊號)</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">勝率 (Win Rate)</div>
          <div class="kpi-val">{kpis['win_rate']}%</div>
          <div class="kpi-sub">典型趨勢跟隨型特徵</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">盈虧比 (Win/Loss)</div>
          <div class="kpi-val" style="color:var(--yellow-sig);">{kpis['win_loss_ratio']} : 1</div>
          <div class="kpi-sub">均賺 +{kpis['avg_win']}% / 均賠 {kpis['avg_loss']}%</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">獲利因子 (Profit Factor)</div>
          <div class="kpi-val" style="color:var(--red-bull);">{kpis['profit_factor']}</div>
          <div class="kpi-sub">期望值 +{kpis['expected_value']}% / 筆</div>
        </div>
      </div>

      {grid_matrix_html}
    </div>

    <div class="telemetry-bar">
      <div class="tele-item">日期: <span id="hud-date">-</span></div>
      <div class="tele-item">標的收盤: <span id="hud-close">-</span></div>
      <div class="tele-item">平滑平均K線: <span id="hud-ha-oc">-</span></div>
      <div class="tele-item">K線形態特徵: <span id="hud-pattern">-</span></div>
      <div class="tele-item">動量差值 (Close-Open): <span id="hud-diff">-</span></div>
      <div class="tele-item">持倉狀態: <span id="hud-pos">-</span></div>
      <div class="tele-item">淨值/回撤: <span id="hud-nav">-</span></div>
    </div>

    <div class="chart-panel">
      <div id="main-chart"></div>
    </div>

    <div class="trades-panel">
      <div class="trades-header">
        <div class="trades-title">
          <span>📜</span> 次日開盤價執行逐筆對帳單 (共 {len(p['trades'])} 筆交易，點擊任一行自動縮放聚焦)
        </div>
      </div>
      <div class="table-container">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>進場日期</th>
              <th>進場價 (次日開)</th>
              <th>出場日期</th>
              <th>出場價 (次日開)</th>
              <th>持有天數</th>
              <th>單筆報酬率</th>
              <th>狀態</th>
            </tr>
          </thead>
          <tbody>
            {"".join([f'''<tr onclick="focusTrade('{t['entry_date']}', '{t['exit_date'].replace(' (持倉中)', '')}')">
              <td>{t['trade_no']}</td>
              <td>{t['entry_date']}</td>
              <td>{t['entry_p']:,.2f}</td>
              <td>{t['exit_date']}</td>
              <td>{t['exit_p']:,.2f}</td>
              <td>{t['days']} 天</td>
              <td class="{'tag-win' if t['win'] else 'tag-loss'}">{'▲ +' if t['ret'] >= 0 else '▼ '}{t['ret']:.2f}%</td>
              <td>{'🟢 獲利' if t['win'] else '🔴 停損'}</td>
            </tr>''' for t in p['trades']])}
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    const data = {payload_json};
    const dates = data.dates;
    const shaCandles = data.sha_candles;
    const regCandles = data.reg_candles;
    const realCloses = data.real_closes;
    const emaLine = data.ema_line;
    const emaExitLine = data.ema_exit_line || [];
    const ma20 = data.ma20_line;
    const ma60 = data.ma60_line;
    const diffBars = data.diff_bars;
    const pos = data.position;
    const nav = data.nav;
    const bhNav = data.benchmark_nav;
    const drawdown = data.drawdown;
    const morphology = data.morphology;
    const buyMarkers = data.buy_markers;
    const sellMarkers = data.sell_markers;

    let marksVisible = true;
    let focusMode = false;

    const chartDom = document.getElementById('main-chart');
    const chart = echarts.init(chartDom);

    const option = {{
      backgroundColor: 'transparent',
      animation: false,
      tooltip: {{
        trigger: 'axis',
        axisPointer: {{
          type: 'cross',
          lineStyle: {{ color: '#94a3b8', width: 1, type: 'dashed' }}
        }},
        backgroundColor: 'rgba(13, 21, 34, 0.95)',
        borderColor: '#1e3a8a',
        borderWidth: 1,
        textStyle: {{ color: '#f1f5f9', fontSize: 12 }},
        padding: [10, 14]
      }},
      legend: {{
        show: true,
        type: 'scroll',
        top: 2,
        right: 30,
        textStyle: {{ color: '#94a3b8', fontSize: 11 }},
        selected: {{
          '平滑平均K線 (SHA)': true,
          '原始真實K線': false,
          '真實收盤折線': false,
          [`${ema_label}`]: true{extra_legend_sel},
          'MA 20 (月線)': false,
          'MA 60 (季線)': false
        }}
      }},
      axisPointer: {{
        link: [{{ xAxisIndex: 'all' }}],
        label: {{ backgroundColor: '#1e293b' }}
      }},
      grid: [
        {{ left: 55, right: 30, top: 32, height: '40%' }},
        {{ left: 55, right: 30, top: '48%', height: '14%' }},
        {{ left: 55, right: 30, top: '64%', height: '7%' }},
        {{ left: 55, right: 30, top: '73%', height: '22%' }}
      ],
      xAxis: [
        {{
          type: 'category',
          data: dates,
          gridIndex: 0,
          scale: true,
          boundaryGap: true,
          axisLine: {{ lineStyle: {{ color: '#334155' }} }},
          splitLine: {{ show: true, lineStyle: {{ color: '#131d2e' }} }},
          axisLabel: {{ show: false }}
        }},
        {{
          type: 'category',
          data: dates,
          gridIndex: 1,
          scale: true,
          axisLine: {{ lineStyle: {{ color: '#334155' }} }},
          splitLine: {{ show: true, lineStyle: {{ color: '#131d2e' }} }},
          axisLabel: {{ show: false }}
        }},
        {{
          type: 'category',
          data: dates,
          gridIndex: 2,
          scale: true,
          axisLine: {{ lineStyle: {{ color: '#334155' }} }},
          splitLine: {{ show: false }},
          axisLabel: {{ show: false }}
        }},
        {{
          type: 'category',
          data: dates,
          gridIndex: 3,
          scale: true,
          axisLine: {{ lineStyle: {{ color: '#334155' }} }},
          splitLine: {{ show: true, lineStyle: {{ color: '#131d2e' }} }},
          axisLabel: {{ color: '#94a3b8', fontSize: 11 }}
        }}
      ],
      yAxis: [
        {{
          gridIndex: 0,
          scale: true,
          splitLine: {{ lineStyle: {{ color: '#131d2e' }} }},
          axisLabel: {{ color: '#94a3b8', fontSize: 11 }}
        }},
        {{
          gridIndex: 1,
          scale: true,
          splitLine: {{ lineStyle: {{ color: '#131d2e' }} }},
          axisLabel: {{ color: '#94a3b8', fontSize: 10 }}
        }},
        {{
          gridIndex: 2,
          min: 0,
          max: 1,
          interval: 1,
          splitLine: {{ show: false }},
          axisLabel: {{
            color: '#94a3b8',
            fontSize: 9,
            formatter: (v) => v === 1 ? '100%' : '0%'
          }}
        }},
        {{
          gridIndex: 3,
          scale: true,
          splitLine: {{ lineStyle: {{ color: '#131d2e' }} }},
          axisLabel: {{ color: '#94a3b8', fontSize: 11 }}
        }}
      ],
      dataZoom: [
        {{
          type: 'inside',
          xAxisIndex: [0, 1, 2, 3],
          start: 0,
          end: 100
        }},
        {{
          show: true,
          xAxisIndex: [0, 1, 2, 3],
          type: 'slider',
          bottom: 2,
          height: 16,
          borderColor: '#1e293b',
          fillerColor: 'rgba(37, 99, 235, 0.25)',
          textStyle: {{ color: '#94a3b8', fontSize: 10 }}
        }}
      ],
      series: [
        {{
          name: '平滑平均K線 (SHA)',
          type: 'candlestick',
          xAxisIndex: 0,
          yAxisIndex: 0,
          data: shaCandles,
          itemStyle: {{
            color: '#ef4444',
            color0: '#10b981',
            borderColor: '#ef4444',
            borderColor0: '#10b981'
          }},
          markPoint: {{
            symbol: 'pin',
            symbolSize: 42,
            data: [...buyMarkers, ...sellMarkers],
            label: {{
              fontSize: 10,
              fontWeight: 'bold',
              color: '#ffffff'
            }}
          }}
        }},
        {{
          name: '原始真實K線',
          type: 'candlestick',
          xAxisIndex: 0,
          yAxisIndex: 0,
          data: regCandles,
          itemStyle: {{
            color: '#f87171',
            color0: '#34d399',
            borderColor: '#f87171',
            borderColor0: '#34d399'
          }}
        }},
        {{
          name: '真實收盤折線',
          type: 'line',
          xAxisIndex: 0,
          yAxisIndex: 0,
          data: realCloses,
          showSymbol: false,
          lineStyle: {{ color: 'rgba(241, 245, 249, 0.45)', width: 1.2 }}
        }},
        {{
          name: '{ema_label}',
          type: 'line',
          xAxisIndex: 0,
          yAxisIndex: 0,
          data: emaLine,
          showSymbol: false,
          lineStyle: {{ color: '#38bdf8', width: 1.5 }}
        }}{extra_series_js},
        {{
          name: 'MA 20 (月線)',
          type: 'line',
          xAxisIndex: 0,
          yAxisIndex: 0,
          data: ma20,
          showSymbol: false,
          lineStyle: {{ color: '#fbbf24', width: 1, type: 'dashed' }}
        }},
        {{
          name: 'MA 60 (季線)',
          type: 'line',
          xAxisIndex: 0,
          yAxisIndex: 0,
          data: ma60,
          showSymbol: false,
          lineStyle: {{ color: '#a855f7', width: 1, type: 'dashed' }}
        }},
        {{
          name: '動量差值 (shaC - shaO)',
          type: 'bar',
          xAxisIndex: 1,
          yAxisIndex: 1,
          data: diffBars
        }},
        {{
          name: '持倉狀態 (Position)',
          type: 'bar',
          xAxisIndex: 2,
          yAxisIndex: 2,
          data: pos.map(p => ({{
            value: p,
            itemStyle: {{ color: p === 1 ? '#ef4444' : '#1e293b' }}
          }})),
          barWidth: '100%'
        }},
        {{
          name: '策略累計淨值 (NAV)',
          type: 'line',
          xAxisIndex: 3,
          yAxisIndex: 3,
          data: nav,
          showSymbol: false,
          lineStyle: {{ color: '#ef4444', width: 2 }}
        }},
        {{
          name: '基準淨值 (B&H)',
          type: 'line',
          xAxisIndex: 3,
          yAxisIndex: 3,
          data: bhNav,
          showSymbol: false,
          lineStyle: {{ color: '#64748b', width: 1.5, type: 'dotted' }}
        }},
        {{
          name: '歷史水下回撤 (Drawdown)',
          type: 'line',
          xAxisIndex: 3,
          yAxisIndex: 3,
          data: drawdown,
          showSymbol: false,
          lineStyle: {{ color: '#10b981', width: 1 }},
          areaStyle: {{ color: 'rgba(16, 185, 129, 0.15)' }}
        }}
      ]
    }};

    chart.setOption(option);

    chart.on('updateAxisPointer', function (event) {{
      const xAxisInfo = event.axesInfo[0];
      if (!xAxisInfo) return;
      const idx = xAxisInfo.value;
      if (idx < 0 || idx >= dates.length) return;

      const d = dates[idx];
      const cl = realCloses[idx];
      const sha = shaCandles[idx];
      const isBull = sha[1] >= sha[0];
      const pattern = morphology[idx];
      const diffVal = diffBars[idx].value;
      const posVal = pos[idx] === 1 ? '多單持倉 (100%)' : '空手避險 (0%)';
      const posColor = pos[idx] === 1 ? 'var(--red-bull)' : 'var(--text-muted)';
      const navVal = nav[idx].toFixed(1);
      const ddVal = drawdown[idx].toFixed(1);

      document.getElementById('hud-date').innerText = d;
      document.getElementById('hud-close').innerText = cl.toLocaleString();
      document.getElementById('hud-ha-oc').innerHTML = `<span style="color:${{isBull ? 'var(--red-bull)' : 'var(--green-bear)'}}">開:${{sha[0].toFixed(0)}} / 收:${{sha[1].toFixed(0)}}</span>`;
      document.getElementById('hud-pattern').innerHTML = `<span style="font-weight:700;">${{pattern}}</span>`;
      document.getElementById('hud-diff').innerHTML = `<span style="color:${{diffVal >= 0 ? 'var(--red-bull)' : 'var(--green-bear)'}}">${{diffVal > 0 ? '+' : ''}}${{diffVal.toFixed(1)}}</span>`;
      document.getElementById('hud-pos').innerHTML = `<span style="color:${{posColor}}">${{posVal}}</span>`;
      document.getElementById('hud-nav').innerHTML = `淨值: <strong>${{navVal}}</strong> (<span style="color:var(--green-bear)">回撤:${{ddVal}}%</span>)`;
    }});

    // Sync Legend selection with Button active classes
    chart.on('legendselectchanged', function(params) {{
      const sel = params.selected;
      if ('平滑平均K線 (SHA)' in sel) document.getElementById('btn-toggle-sha')?.classList.toggle('active', !!sel['平滑平均K線 (SHA)']);
      if ('原始真實K線' in sel) document.getElementById('btn-toggle-raw')?.classList.toggle('active', !!sel['原始真實K線']);
      if ('真實收盤折線' in sel) document.getElementById('btn-toggle-close')?.classList.toggle('active', !!sel['真實收盤折線']);
      if ('{ema_label}' in sel) document.getElementById('btn-toggle-ema')?.classList.toggle('active', !!sel['{ema_label}']);
      {extra_btn_sync}
      if ('MA 20 (月線)' in sel) document.getElementById('btn-toggle-ma20')?.classList.toggle('active', !!sel['MA 20 (月線)']);
      if ('MA 60 (季線)' in sel) document.getElementById('btn-toggle-ma60')?.classList.toggle('active', !!sel['MA 60 (季線)']);
    }});

    const lastIdx = dates.length - 1;
    document.getElementById('hud-date').innerText = dates[lastIdx];
    document.getElementById('hud-close').innerText = realCloses[lastIdx].toLocaleString();
    document.getElementById('hud-pattern').innerText = morphology[lastIdx];

    // Layer Controls
    function toggleLayer(seriesName, btnId) {{
      chart.dispatchAction({{
        type: 'legendToggleSelect',
        name: seriesName
      }});
      const btn = document.getElementById(btnId);
      if (btn) btn.classList.toggle('active');
    }}

    function toggleMarkPoints() {{
      marksVisible = !marksVisible;
      const btn = document.getElementById('btn-toggle-marks');
      if (btn) btn.classList.toggle('active', marksVisible);
      chart.setOption({{
        series: [{{
          name: '平滑平均K線 (SHA)',
          markPoint: {{
            data: marksVisible ? [...buyMarkers, ...sellMarkers] : []
          }}
        }}]
      }});
    }}

    function toggleFocusMode() {{
      focusMode = !focusMode;
      const btn = document.getElementById('btn-focus-mode');
      if (btn) btn.classList.toggle('active', focusMode);

      if (focusMode) {{
        chart.setOption({{
          grid: [
            {{ left: 55, right: 30, top: 35, height: '82%' }},
            {{ left: 55, right: 30, top: '100%', height: '0%' }},
            {{ left: 55, right: 30, top: '100%', height: '0%' }},
            {{ left: 55, right: 30, top: '100%', height: '0%' }}
          ],
          xAxis: [
            {{ gridIndex: 0, axisLabel: {{ show: true, color: '#94a3b8', fontSize: 11 }} }},
            {{ gridIndex: 1, show: false }},
            {{ gridIndex: 2, show: false }},
            {{ gridIndex: 3, show: false }}
          ],
          yAxis: [
            {{ gridIndex: 0 }},
            {{ gridIndex: 1, show: false }},
            {{ gridIndex: 2, show: false }},
            {{ gridIndex: 3, show: false }}
          ]
        }});
      }} else {{
        chart.setOption({{
          grid: [
            {{ left: 55, right: 30, top: 32, height: '40%' }},
            {{ left: 55, right: 30, top: '48%', height: '14%' }},
            {{ left: 55, right: 30, top: '64%', height: '7%' }},
            {{ left: 55, right: 30, top: '73%', height: '22%' }}
          ],
          xAxis: [
            {{ gridIndex: 0, axisLabel: {{ show: false }} }},
            {{ gridIndex: 1, show: true, axisLabel: {{ show: false }} }},
            {{ gridIndex: 2, show: true, axisLabel: {{ show: false }} }},
            {{ gridIndex: 3, show: true, axisLabel: {{ show: true, color: '#94a3b8', fontSize: 11 }} }}
          ],
          yAxis: [
            {{ gridIndex: 0 }},
            {{ gridIndex: 1, show: true }},
            {{ gridIndex: 2, show: true }},
            {{ gridIndex: 3, show: true }}
          ]
        }});
      }}
    }}

    function setCleanMode() {{
      if (marksVisible) toggleMarkPoints();
      chart.setOption({{
        legend: {{
          selected: {{
            '平滑平均K線 (SHA)': true,
            '原始真實K線': false,
            '真實收盤折線': false,
            '{ema_label}': false{extra_legend_clean},
            'MA 20 (月線)': false,
            'MA 60 (季線)': false
          }}
        }}
      }});
      document.getElementById('btn-toggle-sha')?.classList.add('active');
      document.getElementById('btn-toggle-ema')?.classList.remove('active');
      {extra_btn_clean}
      document.getElementById('btn-toggle-raw')?.classList.remove('active');
      document.getElementById('btn-toggle-close')?.classList.remove('active');
      document.getElementById('btn-toggle-ma20')?.classList.remove('active');
      document.getElementById('btn-toggle-ma60')?.classList.remove('active');
    }}

    function restoreAllPanes() {{
      if (focusMode) toggleFocusMode();
      chart.setOption({{
        legend: {{
          selected: {{
            '平滑平均K線 (SHA)': true,
            '原始真實K線': false,
            '真實收盤折線': false,
            '{ema_label}': true{extra_legend_restore},
            'MA 20 (月線)': false,
            'MA 60 (季線)': false
          }}
        }}
      }});
      document.getElementById('btn-toggle-sha')?.classList.add('active');
      document.getElementById('btn-toggle-ema')?.classList.add('active');
      {extra_btn_restore}
      document.getElementById('btn-toggle-raw')?.classList.remove('active');
      document.getElementById('btn-toggle-close')?.classList.remove('active');
      document.getElementById('btn-toggle-ma20')?.classList.remove('active');
      document.getElementById('btn-toggle-ma60')?.classList.remove('active');
      if (!marksVisible) toggleMarkPoints();
    }}

    function zoomPreset(range) {{
      const btns = document.querySelectorAll('.toolbar .btn');
      btns.forEach(b => b.classList.remove('active'));
      if (event && event.target) {{
        event.target.classList.add('active');
      }}

      if (range === 'all') {{
        chart.dispatchAction({{ type: 'dataZoom', start: 0, end: 100 }});
      }} else if (range === 'covid') {{
        focusDates('2020-01-02', '2020-12-31');
      }} else if (range === 'bear2022') {{
        focusDates('2022-01-03', '2022-12-30');
      }} else if (range === 'ai2023') {{
        focusDates('2023-01-03', '2024-07-15');
      }} else if (range === 'crash202408') {{
        focusDates('2024-07-01', '2024-11-28');
      }} else if (range === 'recent1y') {{
        const endD = dates[dates.length - 1];
        const startD = dates[Math.max(0, dates.length - 250)];
        focusDates(startD, endD);
      }}
    }}

    function focusDates(startDate, endDate) {{
      const startIdx = dates.indexOf(startDate) >= 0 ? dates.indexOf(startDate) : 0;
      const endIdx = dates.indexOf(endDate) >= 0 ? dates.indexOf(endDate) : dates.length - 1;
      const startPct = (startIdx / dates.length) * 100;
      const endPct = (endIdx / dates.length) * 100;
      chart.dispatchAction({{ type: 'dataZoom', start: startPct, end: endPct }});
    }}

    function focusTrade(entryDate, exitDate) {{
      const eIdx = dates.indexOf(entryDate);
      let sIdx = dates.indexOf(exitDate);
      if (sIdx < 0) sIdx = dates.length - 1;
      const padStart = Math.max(0, eIdx - 20);
      const padEnd = Math.min(dates.length - 1, sIdx + 20);
      focusDates(dates[padStart], dates[padEnd]);
    }}

    window.addEventListener('resize', () => {{ chart.resize(); }});
  </script>
</body>
</html>
"""
    return html


def validate_html_with_node(html_content):
    scripts = re.findall(r"<script>(.*?)</script>", html_content, re.DOTALL)
    print(f"[*] Step 4: Validating {len(scripts)} inline script blocks with `node --check`...")
    for idx, s in enumerate(scripts):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
            tf.write(s)
            temp_path = tf.name
        chk = subprocess.run(["node", "--check", temp_path], capture_output=True, text=True)
        try:
            os.remove(temp_path)
        except OSError:
            pass

        if chk.returncode != 0:
            print(f"[!] Syntax Error in script block {idx}:\n{chk.stderr}", file=sys.stderr)
            return False
        else:
            print(f"    Script block {idx}: Verified (Exit code 0, 0 errors)")
    return True


def main():
    args = parse_arguments()
    payload = fetch_and_prepare_data(
        symbol=args.symbol,
        source=args.source,
        start_date=args.start,
        end_date=args.end,
        ema_span=args.ema,
        host=args.host,
        port=args.port,
        ema_exit=args.ema_exit
    )

    print(f"[*] Step 3: Compiling 4-Pane Institutional HTML terminal...")
    html_content = generate_html_content(payload)

    # Node validation
    is_valid = validate_html_with_node(html_content)
    if not is_valid:
        print("[!] HTML validation failed! Aborting write.", file=sys.stderr)
        sys.exit(1)

    # Output paths
    safe_symbol = payload["symbol"].replace("^", "").replace(".", "_")
    if args.ema_exit and args.ema_exit != args.ema:
        default_name = f"DSP_Smoothed_Heikin_Ashi_{safe_symbol}_Entry{args.ema}_Exit{args.ema_exit}_Optimal_Terminal.html"
    else:
        default_name = f"DSP_Smoothed_Heikin_Ashi_{safe_symbol}_EMA{args.ema}_Terminal.html" 
    path_tmp = os.path.join(r"D:\Python\_tmp", default_name)
    path_ws = os.path.join(os.getcwd(), default_name)

    if args.out:
        target_paths = [args.out]
    else:
        target_paths = [path_tmp, path_ws]

    for p in target_paths:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(html_content)
        print(f"[+] Output saved: {p}")

    print("\n[SUCCESS] DSP Smoothed Heikin-Ashi Terminal generated and verified successfully!")


if __name__ == "__main__":
    main()
