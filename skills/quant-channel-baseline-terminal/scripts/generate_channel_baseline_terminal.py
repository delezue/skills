#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
quant-channel-baseline-terminal CLI generator
Generate institutional interactive HTML terminal for Channel Baseline and Squeeze Momentum Deluxe.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
import numpy as np
import pandas as pd
import yfinance as yf

def parse_args():
    parser = argparse.ArgumentParser(description="Channel Baseline & Squeeze Deluxe Interactive Terminal Generator")
    parser.add_argument("--symbol", type=str, default="^TWII", help="Ticker symbol (e.g. ^TWII, 2330.TW, 00631L.TW, SPY, QQQ, NVDA)")
    parser.add_argument("--start", type=str, default="2020-01-01", help="Evaluation start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=datetime.today().strftime('%Y-%m-%d'), help="Evaluation end date (YYYY-MM-DD)")
    parser.add_argument("--len", type=int, default=20, help="Momentum & Channel length (default: 20)")
    parser.add_argument("--len-exit", type=int, default=None, help="Channel exit length for asymmetric models (default: same as --len)")
    parser.add_argument("--sig", type=int, default=3, help="Signal smoothing length (default: 3)")
    parser.add_argument("--dfl", type=int, default=28, help="Directional Flux length (default: 28)")
    parser.add_argument("--trs", type=int, default=30, help="Divergence sensitivity threshold (default: 30)")
    parser.add_argument("--model", type=str, default="m1", choices=["m1", "m2", "m3", "m4", "m5"], help="Initial active model (default: m1)")
    parser.add_argument("--out", type=str, default="", help="Custom output HTML path")
    return parser.parse_args()

def fetch_data(symbol, start_date, end_date):
    # Add warm-up: 220 calendar days before start_date
    start_dt = pd.to_datetime(start_date)
    warmup_dt = start_dt - pd.Timedelta(days=220)
    warmup_str = warmup_dt.strftime('%Y-%m-%d')
    
    print(f"Fetching data for {symbol} from {warmup_str} to {end_date} (Warm-up for {start_date})...")
    df = yf.download(symbol, start=warmup_str, end=end_date, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    
    df = df.dropna().copy()
    if df.empty:
        raise ValueError(f"No price data found for symbol: {symbol}")
    
    dates = [d.strftime('%Y-%m-%d') for d in df.index]
    opens = [round(float(v), 2) for v in df['Open'].values]
    highs = [round(float(v), 2) for v in df['High'].values]
    lows = [round(float(v), 2) for v in df['Low'].values]
    closes = [round(float(v), 2) for v in df['Close'].values]
    volumes = [int(v) if not np.isnan(v) else 0 for v in df['Volume'].values] if 'Volume' in df.columns else [0]*len(dates)
    
    # Locate start_idx
    eval_bars = df[df.index >= start_date]
    if eval_bars.empty:
        start_idx = 0
    else:
        start_idx = int(df.index.get_loc(eval_bars.index[0]))
        
    print(f"Fetched {len(dates)} total bars. Evaluation start index: {start_idx} (Date: {dates[start_idx]})")
    return {
        "symbol": symbol,
        "dates": dates,
        "opens": opens,
        "highs": highs,
        "lows": lows,
        "closes": closes,
        "volumes": volumes,
        "start_idx": start_idx
    }

def generate_html(data, init_len, init_sig, init_dfl, init_trs, symbol_name, init_len_exit=None, init_model="m1"):
    if init_len_exit is None:
        init_len_exit = init_len
    raw_json = json.dumps(data)
    
    html = f"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>通道中線模型演算法 × Squeeze Momentum Deluxe 專業看盤終端 ({symbol_name})</title>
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
      --accent-amber: #f59e0b;
      --sqz-high: #ff1100;
      --sqz-mid: #ff5e00;
      --sqz-low: #ffa600;
      --sqz-none: #475569;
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
      padding: 14px 16px;
      overflow-x: hidden;
    }}
    .terminal-wrapper {{
      max-width: 1840px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    /* Top Control Deck */
    .control-deck {{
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
      font-size: 11px;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 4px;
    }}
    .badge-quant {{
      background: rgba(56, 189, 248, 0.15);
      border: 1px solid rgba(56, 189, 248, 0.4);
      color: var(--accent-blue);
      font-size: 11px;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 4px;
    }}
    /* Parameter Sliders Grid */
    .params-grid {{
      display: grid;
      grid-template-columns: repeat(5, 1fr) auto;
      gap: 12px;
      align-items: center;
      margin-bottom: 12px;
    }}
    @media (max-width: 1400px) {{
      .params-grid {{ grid-template-columns: repeat(3, 1fr); }}
    }}
    @media (max-width: 900px) {{
      .params-grid {{ grid-template-columns: 1fr; }}
    }}
    .preset-btns {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 4px;
      justify-content: center;
    }}
    .param-box {{
      background: var(--bg-subpanel);
      border: 1px solid var(--border-color);
      border-radius: 8px;
      padding: 8px 12px;
      display: flex;
      flex-direction: column;
      gap: 5px;
    }}
    .param-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 11px;
    }}
    .param-name {{
      color: var(--text-muted);
      font-weight: 600;
    }}
    .param-val {{
      color: var(--accent-blue);
      font-weight: 800;
      font-size: 13px;
      background: rgba(56, 189, 248, 0.1);
      padding: 1px 7px;
      border-radius: 4px;
      border: 1px solid rgba(56, 189, 248, 0.2);
    }}
    .slider-row input[type="range"] {{
      width: 100%;
      height: 5px;
      border-radius: 3px;
      background: #1e293b;
      outline: none;
      -webkit-appearance: none;
      cursor: pointer;
    }}
    .slider-row input[type="range"]::-webkit-slider-thumb {{
      -webkit-appearance: none;
      width: 13px;
      height: 13px;
      border-radius: 50%;
      background: var(--accent-blue);
      cursor: pointer;
      box-shadow: 0 0 8px rgba(56, 189, 248, 0.5);
    }}
/* preset-btns styled in grid */
    .btn-preset {{
      background: var(--bg-subpanel);
      border: 1px solid var(--border-color);
      color: var(--text-muted);
      padding: 5px 12px;
      border-radius: 6px;
      font-size: 11px;
      cursor: pointer;
      font-weight: 600;
      white-space: nowrap;
      transition: all 0.15s ease;
    }}
    .btn-preset:hover {{
      border-color: var(--border-focus);
      color: #ffffff;
    }}
    .btn-preset.active-preset {{
      background: #1e3a8a;
      border-color: #3b82f6;
      color: #ffffff;
    }}

    /* Model Selector Deck */
    .model-deck {{
      background: rgba(13, 21, 34, 0.7);
      border: 1px solid rgba(56, 189, 248, 0.3);
      border-radius: 8px;
      padding: 8px 14px;
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
    }}
    .model-deck-title {{
      font-size: 12px;
      font-weight: 700;
      color: var(--accent-blue);
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    .model-btn-group {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      flex: 1;
    }}
    .btn-model {{
      background: var(--bg-subpanel);
      border: 1px solid var(--border-color);
      color: var(--text-muted);
      padding: 5px 12px;
      border-radius: 6px;
      font-size: 11.5px;
      cursor: pointer;
      font-weight: 500;
      transition: all 0.15s ease;
    }}
    .btn-model:hover {{
      border-color: var(--border-focus);
      color: #ffffff;
    }}
    .btn-model.active-model {{
      background: #1e3a8a;
      border-color: #38bdf8;
      color: #ffffff;
      font-weight: 700;
      box-shadow: 0 0 10px rgba(56, 189, 248, 0.3);
    }}

    /* KPI Deck */
    .kpi-deck {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 10px;
    }}
    .kpi-mini-card {{
      background: var(--bg-panel);
      border: 1px solid var(--border-color);
      border-radius: 8px;
      padding: 8px 12px;
      display: flex;
      flex-direction: column;
    }}
    .kpi-mini-label {{
      color: var(--text-muted);
      font-size: 10.5px;
      font-weight: 600;
      text-transform: uppercase;
      margin-bottom: 2px;
    }}
    .kpi-mini-val {{
      font-size: 16px;
      font-weight: 800;
      font-feature-settings: "tnum";
    }}

    /* HUD Bar */
    .hud-bar {{
      background: var(--bg-panel);
      border: 1px solid var(--border-color);
      border-radius: 8px;
      padding: 8px 16px;
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      align-items: center;
      font-size: 12px;
    }}
    .hud-cell {{
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    .hud-tag {{
      color: var(--text-muted);
      font-size: 11px;
      font-weight: 600;
    }}
    .hud-num {{
      font-weight: 700;
      color: #ffffff;
    }}

    /* Toolbar */
    .toolbar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
      padding: 4px 2px;
    }}
    .btn-group {{
      display: flex;
      gap: 6px;
      align-items: center;
      flex-wrap: wrap;
    }}
    .btn {{
      background: var(--bg-subpanel);
      border: 1px solid var(--border-color);
      color: var(--text-muted);
      padding: 4px 10px;
      border-radius: 6px;
      font-size: 11.5px;
      cursor: pointer;
      font-weight: 500;
      transition: all 0.15s ease;
    }}
    .btn:hover {{
      background: #1e293b;
      color: #ffffff;
      border-color: var(--border-focus);
    }}
    .btn.active {{
      background: #1e3a8a;
      border-color: #3b82f6;
      color: #ffffff;
      font-weight: 600;
    }}
    .btn-toggle-active {{
      background: rgba(56, 189, 248, 0.15);
      border-color: rgba(56, 189, 248, 0.4);
      color: var(--accent-blue);
    }}

    /* Main Chart */
    .chart-box {{
      background: var(--bg-panel);
      border: 1px solid var(--border-color);
      border-radius: 10px;
      padding: 10px 14px 6px 14px;
      position: relative;
    }}
    #main-interactive-chart {{
      width: 100%;
      height: 740px;
    }}

    /* Bottom Drawer */
    .bottom-panel {{
      background: var(--bg-panel);
      border: 1px solid var(--border-color);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .panel-title {{
      font-size: 13.5px;
      font-weight: 700;
      color: #ffffff;
      margin-bottom: 10px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .table-scroll {{
      max-height: 200px;
      overflow-y: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 11.5px;
    }}
    th {{
      background: var(--bg-subpanel);
      color: var(--text-muted);
      padding: 6px 10px;
      position: sticky;
      top: 0;
      text-align: left;
      border-bottom: 1px solid var(--border-color);
      white-space: nowrap;
    }}
    td {{
      padding: 6px 10px;
      border-bottom: 1px solid rgba(255,255,255,0.04);
      white-space: nowrap;
    }}
    tr:hover td {{
      background: rgba(255,255,255,0.03);
      cursor: pointer;
    }}
    .text-bull {{ color: var(--red-bull); }}
    .text-bear {{ color: var(--green-bear); }}
    .text-yellow {{ color: var(--yellow-sig); }}
    .text-blue {{ color: var(--accent-blue); }}
    .legend-indicator {{
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      margin-right: 4px;
    }}
  </style>
</head>
<body>
  <div class="terminal-wrapper">
    <!-- Top Control Deck -->
    <div class="control-deck">
      <div class="deck-header">
        <div class="branding">
          <span class="logo-title">通道中線模型演算法 × SQUEEZE DELUXE 看盤終端</span>
          <span class="badge-symbol">{symbol_name}</span>
          <span class="badge-quant">2ms DSP 即時重算引擎</span>
        </div>
        <div style="font-size: 12px; color: var(--text-muted);">
          多空標示：<span class="legend-indicator" style="background:#ef4444;"></span><strong>站穩中線 / 多頭 (紅色散點)</strong> | 
          <span class="legend-indicator" style="background:#10b981;"></span><strong>跌破中線 / 空頭 (綠色散點)</strong> | 
          <span style="color:#38bdf8;">中線：霓虹天藍線</span> | 
          <span style="color:#94a3b8;">收盤：灰色透明折線</span>
        </div>
      </div>

      <!-- Sliders -->
      <div class="params-grid">
        <div class="param-box">
          <div class="param-top">
            <span class="param-name">進場長度 len (通道基準與回歸)</span>
            <span class="param-val" id="val-len">{init_len}</span>
          </div>
          <div class="slider-row">
            <input type="range" id="input-len" min="7" max="50" step="1" value="{init_len}" oninput="onParamChange()">
          </div>
        </div>

        <div class="param-box">
          <div class="param-top">
            <span class="param-name">出場長度 len_exit (非對稱中線)</span>
            <span class="param-val" id="val-len-exit">{init_len_exit}</span>
          </div>
          <div class="slider-row">
            <input type="range" id="input-len-exit" min="7" max="50" step="1" value="{init_len_exit}" oninput="onParamChange()">
          </div>
        </div>

        <div class="param-box">
          <div class="param-top">
            <span class="param-name">平滑期數 sig (Signal 訊號線)</span>
            <span class="param-val" id="val-sig">{init_sig}</span>
          </div>
          <div class="slider-row">
            <input type="range" id="input-sig" min="1" max="10" step="1" value="{init_sig}" oninput="onParamChange()">
          </div>
        </div>

        <div class="param-box">
          <div class="param-top">
            <span class="param-name">方向通量 dfl (Directional Flux)</span>
            <span class="param-val" id="val-dfl">{init_dfl}</span>
          </div>
          <div class="slider-row">
            <input type="range" id="input-dfl" min="7" max="50" step="1" value="{init_dfl}" oninput="onParamChange()">
          </div>
        </div>

        <div class="param-box">
          <div class="param-top">
            <span class="param-name">背離靈敏度 trs (Divergence)</span>
            <span class="param-val" id="val-trs">{init_trs}</span>
          </div>
          <div class="slider-row">
            <input type="range" id="input-trs" min="20" max="40" step="1" value="{init_trs}" oninput="onParamChange()">
          </div>
        </div>

        <div class="preset-btns">
          <button class="btn-preset" id="preset-asym-ret" onclick="applyPreset(20, 3, 28, 30, 'preset-asym-ret', 'm1', 32)">👑 非對稱總報酬王 (進20/出32: +283.0%)</button>
          <button class="btn-preset" id="preset-asym-cal" onclick="applyPreset(28, 3, 28, 30, 'preset-asym-cal', 'm1', 21)">🛡️ 非對稱卡瑪冠軍 (進28/出21: +269.9%)</button>
          <button class="btn-preset" id="preset-grid-m1" onclick="applyPreset(37, 3, 28, 30, 'preset-grid-m1', 'm1', 37)">🏆 網格對稱最佳長度 (len 37: +244.2%)</button>
          <button class="btn-preset" id="preset-highwin" onclick="applyPreset(33, 3, 34, 25, 'preset-highwin', 'm5', 33)">🎯 模式5 高勝率波段 (勝率 71.4%, PF 7.68)</button>
          <button class="btn-preset" id="preset-m5-mom" onclick="applyPreset(14, 7, 28, 30, 'preset-m5-mom', 'm5', 14)">⚡ 模式5 敏銳動量突破 (14, 7: +259.2%)</button>
          <button class="btn-preset active-preset" id="preset-best" onclick="applyPreset(20, 3, 28, 30, 'preset-best', 'm1', 20)">⚖️ 經典基準中線 (20, 3: +241.3%)</button>
        </div>
      </div>

      <!-- Multi-Model Architecture Switcher -->
      <div class="model-deck">
        <span class="model-deck-title">🎯 多空分界線核心架構：</span>
        <div class="model-btn-group">
          <button class="btn-model" id="model-m1" onclick="switchModel('m1')">
            <strong>模式 1 (核心)</strong>：通道中線基準穿透 (Close &gt; mid_baseline)
          </button>
          <button class="btn-model" id="model-m2" onclick="switchModel('m2')">
            <strong>模式 2</strong>：通道中線 + 0.2 ATR 裕度
          </button>
          <button class="btn-model" id="model-m3" onclick="switchModel('m3')">
            <strong>模式 3</strong>：雙向 ATR 滯後帶 (±0.2 ATR)
          </button>
          <button class="btn-model" id="model-m4" onclick="switchModel('m4')">
            <strong>模式 4</strong>：中線 + 動量共振 (Close &gt; mid &amp;&amp; Mom &gt; 0)
          </button>
          <button class="btn-model" id="model-m5" onclick="switchModel('m5')">
            <strong>模式 5</strong>：Squeeze Deluxe 二階 Signal 訊號線 (sig &gt; 0)
          </button>
        </div>
      </div>
    </div>

    <!-- Live Performance KPIs -->
    <div class="kpi-deck">
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">策略累積報酬率</span>
        <span class="kpi-mini-val text-bull" id="kpi-tot-ret">--%</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">年化複合報酬 (CAGR)</span>
        <span class="kpi-mini-val text-bull" id="kpi-cagr">--%</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">策略最大回撤 (MDD)</span>
        <span class="kpi-mini-val text-bull" id="kpi-mdd">--%</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">夏普比率 (Sharpe)</span>
        <span class="kpi-mini-val text-blue" id="kpi-sharpe">--</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">卡瑪比率 (Calmar)</span>
        <span class="kpi-mini-val text-blue" id="kpi-calmar">--</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">交易勝率 (Win Rate)</span>
        <span class="kpi-mini-val" id="kpi-winrate">--%</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">盈虧比 (Profit Factor)</span>
        <span class="kpi-mini-val text-bull" id="kpi-pf">--</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">總交易筆數</span>
        <span class="kpi-mini-val" id="kpi-trades">-- 筆</span>
      </div>
      <div class="kpi-mini-card">
        <span class="kpi-mini-label">當前持倉狀態</span>
        <span class="kpi-mini-val text-bull" id="kpi-pos">持倉中</span>
      </div>
    </div>

    <!-- HUD Telemetry Bar -->
    <div class="hud-bar">
      <div class="hud-cell"><span class="hud-tag">日期:</span><span class="hud-num" id="hud-date">--</span></div>
      <div class="hud-cell"><span class="hud-tag">收盤價:</span><span class="hud-num" id="hud-close">--</span></div>
      <div class="hud-cell"><span class="hud-tag">漲跌幅:</span><span class="hud-num" id="hud-change">--</span></div>
      <div class="hud-cell"><span class="hud-tag">通道中線:</span><span class="hud-num" id="hud-mid" style="color:var(--accent-blue);">--</span></div>
      <div class="hud-cell"><span class="hud-tag">距中線乖離:</span><span class="hud-num" id="hud-diff">--</span></div>
      <div class="hud-cell"><span class="hud-tag">多空相態:</span><span class="hud-num" id="hud-regime">--</span></div>
      <div class="hud-cell"><span class="hud-tag">Mom 振盪:</span><span class="hud-num" id="hud-mom">--</span></div>
      <div class="hud-cell"><span class="hud-tag">Signal:</span><span class="hud-num" id="hud-signal">--</span></div>
      <div class="hud-cell"><span class="hud-tag">Squeeze:</span><span class="hud-num" id="hud-sqz">--</span></div>
      <div class="hud-cell"><span class="hud-tag">策略部位:</span><span class="hud-num" id="hud-pos">--</span></div>
    </div>

    <!-- Toolbar -->
    <div class="toolbar">
      <div class="btn-group">
        <span style="font-size: 11px; color: var(--text-muted); margin-right: 4px;">歷史聚焦:</span>
        <button class="btn active" onclick="zoomPreset('all')">全景走勢</button>
        <button class="btn" onclick="zoomPreset('covid2020')">2020 崩盤V轉</button>
        <button class="btn" onclick="zoomPreset('bear2022')">2022 空頭避險</button>
        <button class="btn" onclick="zoomPreset('bull2023_2024')">2023-2024 AI主升段</button>
        <button class="btn" onclick="zoomPreset('recent1y')">近 1 年走勢</button>
        <button class="btn" onclick="zoomPreset('recent6m')">近半年走勢</button>
      </div>

      <div class="btn-group">
        <span style="font-size: 11px; color: var(--text-muted); margin-right: 4px;">圖層與副圖切換:</span>
        <button class="btn btn-toggle-active" id="btn-toggle-scatter" onclick="toggleLayer('scatter')">紅綠散點 (多空相態)</button>
        <button class="btn" id="btn-toggle-candle" onclick="toggleLayer('candle')">K線蠟燭圖</button>
        <button class="btn btn-toggle-active" id="btn-toggle-mid" onclick="toggleLayer('mid')">通道中線</button>
        <button class="btn" id="btn-toggle-band" onclick="toggleLayer('band')">外通道帶 (Band)</button>
        <button class="btn btn-toggle-active" id="btn-toggle-signals" onclick="toggleLayer('signals')">買賣標記</button>
        <button class="btn" id="btn-toggle-subchart" onclick="toggleSubChart()">副圖: Directional Flux</button>
      </div>
    </div>

    <!-- Chart -->
    <div class="chart-box">
      <div id="main-interactive-chart"></div>
    </div>

    <!-- Trade Drawer -->
    <div class="bottom-panel">
      <div class="panel-title">
        <span>即時回測逐筆交易對帳單 (點擊交易列可自動聚焦放大該次進出場走勢)</span>
        <span style="font-size:11px;color:var(--text-muted);font-weight:normal;">Next-Day Open 次日開盤撮合 (嚴格無未來函數)</span>
      </div>
      <div class="table-scroll">
        <table id="trade-log-table">
          <thead>
            <tr>
              <th>#</th><th>進場日期</th><th>進場價 (Open)</th><th>出場日期</th><th>出場價 (Open)</th><th>持倉天數</th><th>交易報酬率 %</th><th>盈虧狀態</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    const rawData = {raw_json};
    const allDates = rawData.dates;
    const allOpens = rawData.opens;
    const allHighs = rawData.highs;
    const allLows = rawData.lows;
    const allCloses = rawData.closes;
    const totalBars = allDates.length;
    const evalStartIdx = rawData.start_idx;
    const evalDates = allDates.slice(evalStartIdx);
    const nEval = evalDates.length;

    let currentModel = '{init_model}';
    let currentLenExit = {init_len_exit};
    let subChartMode = 'flux'; // 'flux' or 'bias'
    let showScatter = true;
    let showCandle = false;
    let showMid = true;
    let showBand = false;
    let showSignals = true;

    const chart = echarts.init(document.getElementById('main-interactive-chart'));

    // Set initial active model button
    const initModelBtn = document.getElementById(`model-${{currentModel}}`);
    if (initModelBtn) initModelBtn.classList.add('active-model');

    // Robust SMA that gracefully handles NaNs
    function ta_sma(arr, len) {{
      const res = new Float64Array(arr.length);
      for (let i = 0; i < arr.length; i++) {{
        if (i < len - 1) {{ res[i] = NaN; continue; }}
        let sum = 0;
        let hasNan = false;
        for (let j = i - len + 1; j <= i; j++) {{
          if (isNaN(arr[j])) {{ hasNan = true; break; }}
          sum += arr[j];
        }}
        res[i] = hasNan ? NaN : sum / len;
      }}
      return res;
    }}

    // Robust RMA that gracefully handles NaNs
    function ta_rma(arr, len) {{
      const res = new Float64Array(arr.length);
      const alpha = 1.0 / len;
      let initIdx = -1;
      for (let i = 0; i < arr.length; i++) {{
        if (!isNaN(arr[i])) {{
          initIdx = i;
          break;
        }}
        res[i] = NaN;
      }}
      if (initIdx !== -1) {{
        res[initIdx] = arr[initIdx];
        for (let i = initIdx + 1; i < arr.length; i++) {{
          if (isNaN(arr[i])) {{
            res[i] = res[i - 1];
          }} else {{
            res[i] = alpha * arr[i] + (1.0 - alpha) * res[i - 1];
          }}
        }}
      }}
      return res;
    }}

    function ta_atr(highs, lows, closes, len) {{
      const n = highs.length;
      const tr = new Float64Array(n);
      tr[0] = highs[0] - lows[0];
      for (let i = 1; i < n; i++) {{
        const tr1 = highs[i] - lows[i];
        const tr2 = Math.abs(highs[i] - closes[i - 1]);
        const tr3 = Math.abs(lows[i] - closes[i - 1]);
        tr[i] = Math.max(tr1, Math.max(tr2, tr3));
      }}
      return ta_rma(tr, len);
    }}

    function ta_highest(arr, len) {{
      const res = new Float64Array(arr.length);
      for (let i = 0; i < arr.length; i++) {{
        if (i < len - 1) {{ res[i] = NaN; }}
        else {{
          let m = -Infinity;
          for (let j = i - len + 1; j <= i; j++) if (arr[j] > m) m = arr[j];
          res[i] = m;
        }}
      }}
      return res;
    }}

    function ta_lowest(arr, len) {{
      const res = new Float64Array(arr.length);
      for (let i = 0; i < arr.length; i++) {{
        if (i < len - 1) {{ res[i] = NaN; }}
        else {{
          let m = Infinity;
          for (let j = i - len + 1; j <= i; j++) if (arr[j] < m) m = arr[j];
          res[i] = m;
        }}
      }}
      return res;
    }}

    function ta_stdev(arr, len) {{
      const res = new Float64Array(arr.length);
      for (let i = 0; i < arr.length; i++) {{
        if (i < len - 1) {{ res[i] = NaN; continue; }}
        let sum = 0;
        let hasNan = false;
        for (let j = i - len + 1; j <= i; j++) {{
          if (isNaN(arr[j])) {{ hasNan = true; break; }}
          sum += arr[j];
        }}
        if (hasNan) {{ res[i] = NaN; continue; }}
        const mean = sum / len;
        let sumSq = 0;
        for (let j = i - len + 1; j <= i; j++) sumSq += (arr[j] - mean) ** 2;
        res[i] = Math.sqrt(sumSq / (len > 1 ? (len - 1) : 1));
      }}
      return res;
    }}

    let currentCalc = null;

    function calculateAll(lenVal, sigVal, dflVal, trsVal, modelKey, lenExitVal) {{
      if (!lenExitVal) lenExitVal = lenVal;
      const hl2 = new Float64Array(totalBars);
      for (let i = 0; i < totalBars; i++) hl2[i] = (allHighs[i] + allLows[i]) / 2.0;

      const av = ta_sma(hl2, lenVal);
      const highest_len = ta_highest(allHighs, lenVal);
      const lowest_len = ta_lowest(allLows, lenVal);

      const mid_baseline = new Float64Array(totalBars);
      const raw_osc = new Float64Array(totalBars);
      for (let i = 0; i < totalBars; i++) {{
        const z_hl2 = (highest_len[i] + lowest_len[i]) / 2.0;
        mid_baseline[i] = (z_hl2 + av[i]) / 2.0;
        const z_width = highest_len[i] - lowest_len[i];
        raw_osc[i] = (z_width === 0 || isNaN(z_width)) ? NaN : (allCloses[i] - mid_baseline[i]) / z_width * 100.0;
      }}

      // Exit baseline for asymmetric model
      let mid_baseline_exit = mid_baseline;
      if (lenExitVal !== lenVal) {{
        const av_exit = ta_sma(hl2, lenExitVal);
        const highest_exit = ta_highest(allHighs, lenExitVal);
        const lowest_exit = ta_lowest(allLows, lenExitVal);
        mid_baseline_exit = new Float64Array(totalBars);
        for (let i = 0; i < totalBars; i++) {{
          const z_hl2_exit = (highest_exit[i] + lowest_exit[i]) / 2.0;
          mid_baseline_exit[i] = (z_hl2_exit + av_exit[i]) / 2.0;
        }}
      }}

      const weights = new Float64Array(lenVal);
      let denom = 0;
      for (let k = 0; k < lenVal; k++) {{
        weights[k] = k - (lenVal - 1) / 2.0;
        denom += weights[k] ** 2;
      }}
      const mom = new Float64Array(totalBars);
      mom.fill(NaN);
      for (let i = lenVal - 1; i < totalBars; i++) {{
        let hasNan = false;
        let sumY = 0;
        let sumWY = 0;
        for (let j = 0; j < lenVal; j++) {{
          const y = raw_osc[i - lenVal + 1 + j];
          if (isNaN(y)) {{ hasNan = true; break; }}
          sumY += y;
          sumWY += weights[j] * y;
        }}
        if (!hasNan && denom !== 0) {{
          const meanY = sumY / lenVal;
          const slope = sumWY / denom;
          mom[i] = meanY + slope * ((lenVal - 1) / 2.0);
        }}
      }}

      const sigSeries = sigVal === 1 ? mom : ta_sma(mom, sigVal);
      const c_stdev = ta_stdev(allCloses, lenVal);
      const atr_len = ta_atr(allHighs, allLows, allCloses, lenVal);
      const sqzType = new Int8Array(totalBars);
      for (let i = 0; i < totalBars; i++) {{
        if (isNaN(c_stdev[i]) || isNaN(atr_len[i])) {{ sqzType[i] = 0; }}
        else {{
          const dev = c_stdev[i];
          const a = atr_len[i];
          if (dev < a * 0.50) sqzType[i] = 3;
          else if (dev < a * 0.75) sqzType[i] = 2;
          else if (dev < a * 1.00) sqzType[i] = 1;
          else sqzType[i] = 0;
        }}
      }}

      const atr_dfl = ta_atr(allHighs, allLows, allCloses, dflVal);
      const chg_h = new Float64Array(totalBars);
      const chg_l = new Float64Array(totalBars);
      for (let i = 1; i < totalBars; i++) {{
        chg_h[i] = Math.max(allHighs[i] - allHighs[i - 1], 0);
        chg_l[i] = Math.max((allLows[i] - allLows[i - 1]) * -1, 0);
      }}
      const rma_h = ta_rma(chg_h, dflVal);
      const rma_l = ta_rma(chg_l, dflVal);
      const x_raw = new Float64Array(totalBars);
      for (let i = 0; i < totalBars; i++) {{
        const tr = atr_dfl[i];
        if (tr === 0 || isNaN(tr)) x_raw[i] = 0;
        else {{
          const up = rma_h[i] / tr;
          const dn = rma_l[i] / tr;
          const sum = up + dn;
          x_raw[i] = sum === 0 ? 0 : (up - dn) / sum;
        }}
      }}
      const dfo = ta_rma(x_raw, Math.max(1, Math.floor(dflVal / 2)));
      for (let i = 0; i < totalBars; i++) dfo[i] *= 100.0;

      // Model-based execution
      const pos = new Int8Array(totalBars);
      let curPos = 0;
      const trades = [];
      let entryI = null;

      for (let i = 1; i < totalBars; i++) {{
        let buySignal = false;
        let sellSignal = false;

        const c_prev = allCloses[i - 1];
        const mid_prev = mid_baseline[i - 1];
        const mid_prev_exit = mid_baseline_exit[i - 1];
        const atr_prev = atr_len[i - 1];
        const mom_prev = mom[i - 1];
        const sig_prev = sigSeries[i - 1];
        const sig_prev2 = i >= 2 ? sigSeries[i - 2] : 0;

        if (modelKey === 'm1') {{
          // 模式 1：通道中線基準穿透
          buySignal = c_prev > mid_prev;
          sellSignal = c_prev < mid_prev_exit;
        }} else if (modelKey === 'm2') {{
          // 模式 2：通道中線 + 0.2 ATR 裕度
          buySignal = c_prev > (mid_prev + 0.2 * atr_prev);
          sellSignal = c_prev < mid_prev_exit;
        }} else if (modelKey === 'm3') {{
          // 模式 3：雙向 ATR 滯後帶
          buySignal = c_prev > (mid_prev + 0.2 * atr_prev);
          sellSignal = c_prev < (mid_prev_exit - 0.2 * atr_prev);
        }} else if (modelKey === 'm4') {{
          // 模式 4：中線 + 動量共振
          buySignal = (c_prev > mid_prev) && (mom_prev > 0);
          sellSignal = c_prev < mid_prev_exit;
        }} else if (modelKey === 'm5') {{
          // 模式 5：Squeeze Deluxe sig > 0
          buySignal = sig_prev > 0 && sig_prev2 <= 0;
          sellSignal = sig_prev < 0 && sig_prev2 >= 0;
        }}

        if (buySignal && curPos === 0) {{
          curPos = 1;
          entryI = i;
        }} else if (sellSignal && curPos === 1) {{
          curPos = 0;
          if (entryI !== null && entryI >= evalStartIdx) {{
            const retPct = (allOpens[i] - allOpens[entryI]) / allOpens[entryI] * 100.0;
            trades.push({{
              entry_idx: entryI,
              exit_idx: i,
              entry_date: allDates[entryI],
              exit_date: allDates[i],
              entry_price: allOpens[entryI],
              exit_price: allOpens[i],
              return_pct: Number(retPct.toFixed(2)),
              holding_days: Math.round((new Date(allDates[i]) - new Date(allDates[entryI])) / 86400000),
              win: retPct > 0
            }});
          }}
          entryI = null;
        }}
        pos[i] = curPos;
      }}

      if (curPos === 1 && entryI !== null && entryI >= evalStartIdx) {{
        const retPct = (allCloses[totalBars - 1] - allOpens[entryI]) / allOpens[entryI] * 100.0;
        trades.push({{
          entry_idx: entryI,
          exit_idx: totalBars - 1,
          entry_date: allDates[entryI],
          exit_date: allDates[totalBars - 1] + " (持倉中)",
          entry_price: allOpens[entryI],
          exit_price: allCloses[totalBars - 1],
          return_pct: Number(retPct.toFixed(2)),
          holding_days: Math.round((new Date(allDates[totalBars - 1]) - new Date(allDates[entryI])) / 86400000),
          win: retPct > 0
        }});
      }}

      const nav = new Float64Array(nEval);
      let cash = 100.0;
      let shs = 0.0;
      nav[0] = 100.0;
      if (pos[evalStartIdx] === 1) {{
        shs = cash / allOpens[evalStartIdx];
        cash = 0;
        nav[0] = shs * allCloses[evalStartIdx];
      }}

      for (let k = 1; k < nEval; k++) {{
        const i = evalStartIdx + k;
        if (pos[i] === 1 && pos[i - 1] === 0) {{
          shs = cash / allOpens[i];
          cash = 0;
          nav[k] = shs * allCloses[i];
        }} else if (pos[i] === 0 && pos[i - 1] === 1) {{
          cash = shs * allOpens[i];
          shs = 0;
          nav[k] = cash;
        }} else if (pos[i] === 1) {{
          nav[k] = shs * allCloses[i];
        }} else {{
          nav[k] = cash;
        }}
      }}

      const navBase = nav[0];
      for (let k = 0; k < nEval; k++) nav[k] = nav[k] / navBase * 100.0;
      let peak = 100.0;
      let mdd = 0;
      for (let k = 0; k < nEval; k++) {{
        if (nav[k] > peak) peak = nav[k];
        const dd = (nav[k] - peak) / peak * 100.0;
        if (dd < mdd) mdd = dd;
      }}
      const totRet = nav[nEval - 1] - 100.0;
      const years = (new Date(evalDates[nEval - 1]) - new Date(evalDates[0])) / (365.25 * 86400000);
      const cagr = (Math.pow(nav[nEval - 1] / 100.0, 1.0 / years) - 1.0) * 100.0;

      let sumRet = 0, sumRetSq = 0;
      for (let k = 1; k < nEval; k++) {{
        const r = (nav[k] - nav[k - 1]) / nav[k - 1];
        sumRet += r;
        sumRetSq += r * r;
      }}
      const meanRet = sumRet / (nEval - 1);
      const varRet = (sumRetSq / (nEval - 1)) - (meanRet * meanRet);
      const stdRet = Math.sqrt(Math.max(0, varRet));
      const sharpe = stdRet > 0 ? (meanRet * 252) / (stdRet * Math.sqrt(252)) : 0;
      const calmar = Math.abs(mdd) > 0 ? cagr / Math.abs(mdd) : 0;

      const wins = trades.filter(t => t.win).map(t => t.return_pct);
      const losses = trades.filter(t => !t.win).map(t => t.return_pct);
      const winRate = trades.length > 0 ? (wins.length / trades.length * 100.0) : 0;
      const sumWin = wins.reduce((a, b) => a + b, 0);
      const sumLoss = Math.abs(losses.reduce((a, b) => a + b, 0));
      const profitFactor = sumLoss > 0 ? (sumWin / sumLoss) : (sumWin > 0 ? 99.9 : 0);

      const evalCloses = allCloses.slice(evalStartIdx);
      const evalCandles = [];
      const evalMid = [];
      const evalMidExit = [];
      const evalUpper = [];
      const evalLower = [];
      const evalBiasBar = [];
      const evalMomBar = [];
      const evalSig = [];
      const evalSqzDots = [];
      const evalDfo = [];
      const evalPos = [];
      const scatterPoints = [];
      const buyMarkers = [];
      const sellMarkers = [];

      for (let k = 0; k < nEval; k++) {{
        const i = evalStartIdx + k;
        const d = evalDates[k];
        const cl = allCloses[i];
        evalCandles.push([allOpens[i], cl, allLows[i], allHighs[i]]);
        
        const mBaseline = isNaN(mid_baseline[i]) ? null : Number(mid_baseline[i].toFixed(2));
        evalMid.push(mBaseline);
        const mBaselineExit = isNaN(mid_baseline_exit[i]) ? null : Number(mid_baseline_exit[i].toFixed(2));
        evalMidExit.push(mBaselineExit);
        evalUpper.push(isNaN(highest_len[i]) ? null : Number(highest_len[i].toFixed(2)));
        evalLower.push(isNaN(lowest_len[i]) ? null : Number(lowest_len[i].toFixed(2)));

        // Bias %
        let biasPct = 0;
        if (mBaseline !== null && mBaseline > 0) {{
          biasPct = ((cl - mBaseline) / mBaseline) * 100.0;
        }}
        evalBiasBar.push({{
          value: Number(biasPct.toFixed(2)),
          itemStyle: {{ color: biasPct >= 0 ? '#ef4444' : '#10b981' }}
        }});

        const mVal = mom[i];
        if (isNaN(mVal)) {{
          evalMomBar.push({{ value: 0, itemStyle: {{ color: '#64748b' }} }});
        }} else {{
          const prevM = k > 0 && !isNaN(mom[i - 1]) ? mom[i - 1] : mVal;
          let col = '#ef4444';
          if (mVal >= 0) {{ col = mVal >= prevM ? '#ef4444' : '#b91c1c'; }}
          else {{ col = mVal <= prevM ? '#10b981' : '#047857'; }}
          evalMomBar.push({{ value: Number(mVal.toFixed(2)), itemStyle: {{ color: col }} }});
        }}

        const sVal = sigSeries[i];
        evalSig.push(isNaN(sVal) ? null : Number(sVal.toFixed(2)));

        const sq = sqzType[i];
        let sqCol = '#334155', sqSize = 3;
        if (sq === 3) {{ sqCol = '#ff1100'; sqSize = 5; }}
        else if (sq === 2) {{ sqCol = '#ff5e00'; sqSize = 4.5; }}
        else if (sq === 1) {{ sqCol = '#ffa600'; sqSize = 4; }}
        evalSqzDots.push({{ value: [d, 0], itemStyle: {{ color: sqCol }}, symbolSize: sqSize }});

        evalDfo.push(isNaN(dfo[i]) ? null : Number(dfo[i].toFixed(2)));
        evalPos.push(pos[i]);

        // Dynamic coloring of scatter points
        let isBull = false;
        if (modelKey === 'm5') {{
          isBull = (sVal !== null && !isNaN(sVal) && sVal >= 0);
        }} else {{
          isBull = (mBaseline !== null && cl >= mBaseline);
        }}
        const ptColor = isBull ? '#ef4444' : '#10b981';
        scatterPoints.push({{
          value: [d, cl],
          itemStyle: {{ color: ptColor, borderColor: '#ffffff', borderWidth: 0.5 }},
          symbolSize: 5.5
        }});
      }}

      trades.forEach(t => {{
        const bIdx = t.entry_idx - evalStartIdx;
        if (bIdx >= 0 && bIdx < nEval) {{
          buyMarkers.push({{
            name: 'Buy',
            coord: [evalDates[bIdx], t.entry_price],
            value: '買',
            symbol: 'triangle',
            symbolSize: 13,
            symbolRotate: 0,
            symbolOffset: [0, 13],
            itemStyle: {{ color: '#ef4444', borderColor: '#ffffff', borderWidth: 1 }},
            label: {{ color: '#ffffff', fontSize: 10, offset: [0, 11], fontWeight: 'bold' }}
          }});
        }}
        const sIdx = t.exit_idx - evalStartIdx;
        if (sIdx >= 0 && sIdx < nEval && !String(t.exit_date).includes('持倉')) {{
          sellMarkers.push({{
            name: 'Exit',
            coord: [evalDates[sIdx], t.exit_price],
            value: '出',
            symbol: 'triangle',
            symbolSize: 13,
            symbolRotate: 180,
            symbolOffset: [0, -13],
            itemStyle: {{ color: '#10b981', borderColor: '#ffffff', borderWidth: 1 }},
            label: {{ color: '#ffffff', fontSize: 10, offset: [0, -11], fontWeight: 'bold' }}
          }});
        }}
      }});

      return {{
        model: modelKey,
        len: lenVal, sig: sigVal, dfl: dflVal, trs: trsVal,
        totRet: Number(totRet.toFixed(2)), cagr: Number(cagr.toFixed(2)),
        mdd: Number(mdd.toFixed(2)), sharpe: Number(sharpe.toFixed(2)),
        calmar: Number(calmar.toFixed(2)), winRate: Number(winRate.toFixed(1)),
        profitFactor: Number(profitFactor.toFixed(2)), trades: trades,
        evalCloses: evalCloses, evalCandles: evalCandles, evalMid: evalMid, evalMidExit: (lenExitVal !== lenVal) ? evalMidExit : null, isAsymmetric: (lenExitVal !== lenVal), lenVal: lenVal, lenExitVal: lenExitVal,
        evalUpper: evalUpper, evalLower: evalLower, evalBiasBar: evalBiasBar,
        evalMomBar: evalMomBar, evalSig: evalSig, evalSqzDots: evalSqzDots,
        evalDfo: evalDfo, evalPos: evalPos, scatterPoints: scatterPoints,
        buyMarkers: buyMarkers, sellMarkers: sellMarkers,
        curPos: pos[totalBars - 1] === 1 ? '多單持倉中' : '空手避險'
      }};
    }}

    function updateDOM(calc) {{
      document.getElementById('kpi-tot-ret').innerText = `${{calc.totRet > 0 ? '+' : ''}}${{calc.totRet.toFixed(2)}}%`;
      document.getElementById('kpi-cagr').innerText = `${{calc.cagr.toFixed(2)}}%`;
      document.getElementById('kpi-mdd').innerText = `${{calc.mdd.toFixed(2)}}%`;
      document.getElementById('kpi-sharpe').innerText = calc.sharpe.toFixed(2);
      document.getElementById('kpi-calmar').innerText = calc.calmar.toFixed(2);
      document.getElementById('kpi-winrate').innerText = `${{calc.winRate.toFixed(1)}}%`;
      document.getElementById('kpi-pf').innerText = calc.profitFactor.toFixed(2);
      document.getElementById('kpi-trades').innerText = `${{calc.trades.length}} 筆`;
      document.getElementById('kpi-pos').innerHTML = calc.curPos === '多單持倉中' ? 
        '<span class="text-bull">● 持倉中 (多頭)</span>' : '<span style="color:var(--text-muted);">○ 空手避險</span>';

      const tbody = document.querySelector('#trade-log-table tbody');
      tbody.innerHTML = '';
      calc.trades.forEach((t, idx) => {{
        const tr = document.createElement('tr');
        const winClass = t.win ? 'text-bull' : 'text-bear';
        tr.innerHTML = `
          <td>${{idx + 1}}</td>
          <td><strong>${{t.entry_date}}</strong></td>
          <td>${{t.entry_price.toLocaleString()}}</td>
          <td><strong>${{t.exit_date}}</strong></td>
          <td>${{t.exit_price.toLocaleString()}}</td>
          <td>${{t.holding_days}}天</td>
          <td class="${{winClass}}"><strong>${{t.return_pct > 0 ? '+' : ''}}${{t.return_pct.toFixed(2)}}%</strong></td>
          <td><span class="${{winClass}}">${{t.win ? 'PROFIT' : 'LOSS'}}</span></td>
        `;
        tr.onclick = () => focusTrade(t.entry_date, t.exit_date);
        tbody.appendChild(tr);
      }});
    }}

    function renderChart(calc) {{
      const markPoints = showSignals ? [ ...calc.buyMarkers, ...calc.sellMarkers ] : [];

      // Sub-chart 3 data: Flux or Bias %
      let pane3Series = [];
      
      if (subChartMode === 'flux') {{
        pane3Series = [
          {{
            name: 'Directional Flux',
            type: 'line',
            xAxisIndex: 2,
            yAxisIndex: 2,
            data: calc.evalDfo,
            showSymbol: false,
            itemStyle: {{ color: '#06b6d4' }},
            lineStyle: {{ width: 1.5 }},
            areaStyle: {{
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                {{ offset: 0, color: 'rgba(6, 182, 212, 0.3)' }},
                {{ offset: 1, color: 'rgba(6, 182, 212, 0.02)' }}
              ])
            }},
            markLine: {{ silent: true, data: [{{ yAxis: 0, lineStyle: {{ color: '#475569', width: 1 }} }}] }}
          }}
        ];
      }} else {{
        pane3Series = [
          {{
            name: '中線乖離率 (Bias %)',
            type: 'bar',
            xAxisIndex: 2,
            yAxisIndex: 2,
            data: calc.evalBiasBar,
            barWidth: '70%',
            markLine: {{ silent: true, data: [{{ yAxis: 0, lineStyle: {{ color: '#64748b', width: 1 }} }}] }}
          }}
        ];
      }}

      const option = {{
        backgroundColor: 'transparent',
        animation: false,
        tooltip: {{
          trigger: 'axis',
          axisPointer: {{ type: 'cross', lineStyle: {{ color: '#64748b', type: 'dashed' }} }},
          backgroundColor: 'rgba(13, 21, 34, 0.95)',
          borderColor: '#1e293b',
          textStyle: {{ color: '#f1f5f9', fontSize: 12 }},
          formatter: function() {{ return ''; }}
        }},
        axisPointer: {{ link: [{{ xAxisIndex: 'all' }}] }},
        grid: [
          {{ left: 55, right: 25, top: 25, height: '48%' }},
          {{ left: 55, right: 25, top: '57%', height: '20%' }},
          {{ left: 55, right: 25, top: '80%', height: '9%' }},
          {{ left: 55, right: 25, top: '91%', height: '5%' }}
        ],
        xAxis: [
          {{ type: 'category', data: evalDates, gridIndex: 0, boundaryGap: true, axisLine: {{ lineStyle: {{ color: '#334155' }} }}, axisLabel: {{ show: false }} }},
          {{ type: 'category', data: evalDates, gridIndex: 1, boundaryGap: true, axisLine: {{ lineStyle: {{ color: '#334155' }} }}, axisLabel: {{ show: false }} }},
          {{ type: 'category', data: evalDates, gridIndex: 2, boundaryGap: true, axisLine: {{ lineStyle: {{ color: '#334155' }} }}, axisLabel: {{ show: false }} }},
          {{ type: 'category', data: evalDates, gridIndex: 3, boundaryGap: true, axisLine: {{ lineStyle: {{ color: '#334155' }} }}, axisLabel: {{ color: '#94a3b8', fontSize: 11 }} }}
        ],
        yAxis: [
          {{ type: 'value', gridIndex: 0, scale: true, splitLine: {{ lineStyle: {{ color: '#1e293b' }} }}, axisLabel: {{ color: '#94a3b8' }} }},
          {{ type: 'value', gridIndex: 1, splitLine: {{ lineStyle: {{ color: '#1e293b' }} }}, axisLabel: {{ color: '#94a3b8' }} }},
          {{ type: 'value', gridIndex: 2, splitLine: {{ lineStyle: {{ color: '#1e293b' }} }}, axisLabel: {{ color: '#94a3b8', fontSize: 10 }} }},
          {{ type: 'value', gridIndex: 3, splitLine: {{ show: false }}, axisLabel: {{ show: false }}, min: 0, max: 1.2 }}
        ],
        dataZoom: [
          {{ type: 'inside', xAxisIndex: [0, 1, 2, 3] }},
          {{ type: 'slider', xAxisIndex: [0, 1, 2, 3], bottom: 2, height: 16, borderColor: '#1e293b', fillerColor: 'rgba(59, 130, 246, 0.2)', textStyle: {{ color: '#94a3b8', fontSize: 10 }} }}
        ],
        series: [
          {{
            name: '收盤價 (灰色透明)',
            type: 'line',
            xAxisIndex: 0,
            yAxisIndex: 0,
            data: calc.evalCloses,
            showSymbol: false,
            itemStyle: {{ color: 'rgba(148, 163, 184, 0.45)' }},
            lineStyle: {{ color: 'rgba(148, 163, 184, 0.45)', width: 1.8 }},
            markPoint: {{ data: markPoints }},
            z: 2
          }},
          {{
            name: '股價散狀圖 (多空相態)',
            type: 'scatter',
            xAxisIndex: 0,
            yAxisIndex: 0,
            data: showScatter ? calc.scatterPoints : [],
            silent: false,
            z: 5
          }},
          {{
            name: 'K線',
            type: 'candlestick',
            xAxisIndex: 0,
            yAxisIndex: 0,
            data: showCandle ? calc.evalCandles : [],
            itemStyle: {{ color: 'rgba(239, 68, 68, 0.65)', color0: 'rgba(16, 185, 129, 0.65)', borderColor: '#ef4444', borderColor0: '#10b981' }},
            z: 1
          }},
          {{
            name: '通道中線 (進場 mid)',
            type: 'line',
            xAxisIndex: 0,
            yAxisIndex: 0,
            data: showMid ? calc.evalMid : [],
            showSymbol: false,
            itemStyle: {{ color: '#38bdf8' }},
            lineStyle: {{ width: 2.2, type: 'solid' }},
            z: 4
          }},
          ...(calc.evalMidExit ? [{{
            name: `出場通道中線 (len ${{calc.lenExitVal}})`,
            type: 'line',
            xAxisIndex: 0,
            yAxisIndex: 0,
            data: showMid ? calc.evalMidExit : [],
            showSymbol: false,
            itemStyle: {{ color: '#c084fc' }},
            lineStyle: {{ width: 1.8, type: 'dashed' }},
            z: 4
          }}] : []),
          {{
            name: '外通道上界',
            type: 'line',
            xAxisIndex: 0,
            yAxisIndex: 0,
            data: showBand ? calc.evalUpper : [],
            showSymbol: false,
            itemStyle: {{ color: 'rgba(56, 189, 248, 0.4)' }},
            lineStyle: {{ width: 1, type: 'dashed' }},
            z: 3
          }},
          {{
            name: '外通道下界',
            type: 'line',
            xAxisIndex: 0,
            yAxisIndex: 0,
            data: showBand ? calc.evalLower : [],
            showSymbol: false,
            itemStyle: {{ color: 'rgba(56, 189, 248, 0.4)' }},
            lineStyle: {{ width: 1, type: 'dashed' }},
            z: 3
          }},
          {{
            name: 'Mom 振盪柱',
            type: 'bar',
            xAxisIndex: 1,
            yAxisIndex: 1,
            data: calc.evalMomBar,
            barWidth: '70%'
          }},
          {{
            name: 'Signal 訊號線',
            type: 'line',
            xAxisIndex: 1,
            yAxisIndex: 1,
            data: calc.evalSig,
            showSymbol: false,
            itemStyle: {{ color: '#fbbf24' }},
            lineStyle: {{ width: 2 }},
            markLine: {{
              silent: true,
              data: [
                {{ yAxis: 0, lineStyle: {{ color: '#64748b', width: 1 }} }},
                {{ yAxis: calc.trs, lineStyle: {{ color: 'rgba(239, 68, 68, 0.4)', type: 'dashed' }} }},
                {{ yAxis: -calc.trs, lineStyle: {{ color: 'rgba(16, 185, 129, 0.4)', type: 'dashed' }} }}
              ]
            }}
          }},
          {{
            name: 'Squeeze 擠壓點',
            type: 'scatter',
            xAxisIndex: 1,
            yAxisIndex: 1,
            data: calc.evalSqzDots,
            silent: true
          }},
          ...pane3Series,
          {{
            name: '策略部位',
            type: 'bar',
            xAxisIndex: 3,
            yAxisIndex: 3,
            data: calc.evalPos.map(p => ({{
              value: p,
              itemStyle: {{ color: p === 1 ? 'rgba(239, 68, 68, 0.7)' : 'rgba(71, 85, 105, 0.3)' }}
            }})),
            barWidth: '100%'
          }}
        ]
      }};
      chart.setOption(option, true);
    }}

    function onParamChange() {{
      const lenVal = parseInt(document.getElementById('input-len').value);
      const lenExitElem = document.getElementById('input-len-exit');
      const lenExitVal = lenExitElem ? parseInt(lenExitElem.value) : lenVal;
      const sigVal = parseInt(document.getElementById('input-sig').value);
      const dflVal = parseInt(document.getElementById('input-dfl').value);
      const trsVal = parseInt(document.getElementById('input-trs').value);

      document.getElementById('val-len').innerText = lenVal;
      if (document.getElementById('val-len-exit')) {{
        document.getElementById('val-len-exit').innerText = lenExitVal;
      }}
      document.getElementById('val-sig').innerText = sigVal;
      document.getElementById('val-dfl').innerText = dflVal;
      document.getElementById('val-trs').innerText = trsVal;

      document.querySelectorAll('.btn-preset').forEach(b => b.classList.remove('active-preset'));

      currentCalc = calculateAll(lenVal, sigVal, dflVal, trsVal, currentModel, lenExitVal);
      updateDOM(currentCalc);
      renderChart(currentCalc);
    }}

    function applyPreset(len, sig, dfl, trs, btnId, targetModel, lenExit) {{
      if (!lenExit) lenExit = len;
      document.getElementById('input-len').value = len;
      const lenExitElem = document.getElementById('input-len-exit');
      if (lenExitElem) lenExitElem.value = lenExit;
      document.getElementById('input-sig').value = sig;
      document.getElementById('input-dfl').value = dfl;
      document.getElementById('input-trs').value = trs;

      document.getElementById('val-len').innerText = len;
      if (document.getElementById('val-len-exit')) {{
        document.getElementById('val-len-exit').innerText = lenExit;
      }}
      document.getElementById('val-sig').innerText = sig;
      document.getElementById('val-dfl').innerText = dfl;
      document.getElementById('val-trs').innerText = trs;

      document.querySelectorAll('.btn-preset').forEach(b => b.classList.remove('active-preset'));
      if (btnId) {{
        const el = document.getElementById(btnId);
        if (el) el.classList.add('active-preset');
      }}

      if (targetModel && targetModel !== currentModel) {{
        currentModel = targetModel;
        document.querySelectorAll('.btn-model').forEach(b => b.classList.remove('active-model'));
        const mBtn = document.getElementById(`model-${{targetModel}}`);
        if (mBtn) mBtn.classList.add('active-model');
      }}

      currentCalc = calculateAll(len, sig, dfl, trs, currentModel, lenExit);
      updateDOM(currentCalc);
      renderChart(currentCalc);
    }}

    function switchModel(modelKey) {{
      currentModel = modelKey;
      document.querySelectorAll('.btn-model').forEach(b => b.classList.remove('active-model'));
      const activeBtn = document.getElementById(`model-${{modelKey}}`);
      if (activeBtn) activeBtn.classList.add('active-model');

      const lenVal = parseInt(document.getElementById('input-len').value);
      const lenExitElem = document.getElementById('input-len-exit');
      const lenExitVal = lenExitElem ? parseInt(lenExitElem.value) : lenVal;
      const sigVal = parseInt(document.getElementById('input-sig').value);
      const dflVal = parseInt(document.getElementById('input-dfl').value);
      const trsVal = parseInt(document.getElementById('input-trs').value);

      currentCalc = calculateAll(lenVal, sigVal, dflVal, trsVal, currentModel, lenExitVal);
      updateDOM(currentCalc);
      renderChart(currentCalc);
    }}

    function toggleLayer(type) {{
      if (type === 'scatter') {{
        showScatter = !showScatter;
        document.getElementById('btn-toggle-scatter').classList.toggle('btn-toggle-active');
      }} else if (type === 'candle') {{
        showCandle = !showCandle;
        document.getElementById('btn-toggle-candle').classList.toggle('btn-toggle-active');
      }} else if (type === 'mid') {{
        showMid = !showMid;
        document.getElementById('btn-toggle-mid').classList.toggle('btn-toggle-active');
      }} else if (type === 'band') {{
        showBand = !showBand;
        document.getElementById('btn-toggle-band').classList.toggle('btn-toggle-active');
      }} else if (type === 'signals') {{
        showSignals = !showSignals;
        document.getElementById('btn-toggle-signals').classList.toggle('btn-toggle-active');
      }}
      renderChart(currentCalc);
    }}

    function toggleSubChart() {{
      if (subChartMode === 'flux') {{
        subChartMode = 'bias';
        document.getElementById('btn-toggle-subchart').innerText = '副圖: 中線乖離率 (Bias %)';
        document.getElementById('btn-toggle-subchart').classList.add('btn-toggle-active');
      }} else {{
        subChartMode = 'flux';
        document.getElementById('btn-toggle-subchart').innerText = '副圖: Directional Flux';
        document.getElementById('btn-toggle-subchart').classList.remove('btn-toggle-active');
      }}
      renderChart(currentCalc);
    }}

    chart.on('updateAxisPointer', function(event) {{
      const xInfo = event.axesInfo[0];
      if (!xInfo) return;
      const idx = xInfo.value;
      if (idx < 0 || idx >= evalDates.length) return;

      const d = evalDates[idx];
      const cl = currentCalc.evalCloses[idx];
      const prevCl = idx > 0 ? currentCalc.evalCloses[idx - 1] : cl;
      const chgPct = ((cl - prevCl) / prevCl * 100).toFixed(2);
      const chgSign = chgPct > 0 ? '+' : '';
      const chgColor = chgPct >= 0 ? 'var(--red-bull)' : 'var(--green-bear)';

      const mBaseline = currentCalc.evalMid[idx];
      let diffStr = '--', diffColor = 'var(--text-muted)';
      let isBull = false;

      if (mBaseline !== null) {{
        const diff = cl - mBaseline;
        const diffPct = (diff / mBaseline * 100).toFixed(2);
        const sign = diff >= 0 ? '+' : '';
        diffColor = diff >= 0 ? 'var(--red-bull)' : 'var(--green-bear)';
        diffStr = `<span style="color:${{diffColor}}">${{sign}}${{diff.toFixed(0)}} 點 (${{sign}}${{diffPct}}%)</span>`;
        isBull = diff >= 0;
      }}

      if (currentModel === 'm5') {{
        const sVal = currentCalc.evalSig[idx];
        isBull = (sVal >= 0);
      }}

      const regimeText = isBull ? '🔴 站穩中線 (多頭)' : '🟢 跌破中線 (空頭)';
      const regimeColor = isBull ? 'var(--red-bull)' : 'var(--green-bear)';

      const mVal = currentCalc.evalMomBar[idx] ? currentCalc.evalMomBar[idx].value : 0;
      const mColor = currentCalc.evalMomBar[idx] ? currentCalc.evalMomBar[idx].itemStyle.color : '#fff';
      const sVal = currentCalc.evalSig[idx];

      const sqzDot = currentCalc.evalSqzDots[idx];
      let sqzText = '無擠壓 (擴張)', sqzColor = 'var(--text-muted)';
      if (sqzDot.itemStyle.color === '#ff1100') {{ sqzText = '🔴 極度擠壓 (High)'; sqzColor = 'var(--sqz-high)'; }}
      else if (sqzDot.itemStyle.color === '#ff5e00') {{ sqzText = '🟠 中度擠壓 (Mid)'; sqzColor = 'var(--sqz-mid)'; }}
      else if (sqzDot.itemStyle.color === '#ffa600') {{ sqzText = '🟡 輕度擠壓 (Low)'; sqzColor = 'var(--sqz-low)'; }}

      const posVal = currentCalc.evalPos[idx] === 1 ? '多單持倉 (100%)' : '空手避險 (0%)';
      const posColor = currentCalc.evalPos[idx] === 1 ? 'var(--red-bull)' : 'var(--text-muted)';

      document.getElementById('hud-date').innerText = d;
      document.getElementById('hud-close').innerText = cl.toLocaleString();
      document.getElementById('hud-change').innerHTML = `<span style="color:${{chgColor}}">${{chgSign}}${{chgPct}}%</span>`;
      document.getElementById('hud-mid').innerText = mBaseline !== null ? mBaseline.toLocaleString() : '--';
      document.getElementById('hud-diff').innerHTML = diffStr;
      document.getElementById('hud-regime').innerHTML = `<span style="color:${{regimeColor}}">${{regimeText}}</span>`;
      document.getElementById('hud-mom').innerHTML = `<span style="color:${{mColor}}">${{mVal > 0 ? '+' : ''}}${{mVal.toFixed(2)}}</span>`;
      document.getElementById('hud-signal').innerHTML = `<span style="color:var(--yellow-sig)">${{sVal > 0 ? '+' : ''}}${{sVal.toFixed(2)}}</span>`;
      document.getElementById('hud-sqz').innerHTML = `<span style="color:${{sqzColor}}">${{sqzText}}</span>`;
      document.getElementById('hud-pos').innerHTML = `<span style="color:${{posColor}}">${{posVal}}</span>`;
    }});

    function zoomPreset(range) {{
      const btns = document.querySelectorAll('.toolbar .btn');
      btns.forEach(b => b.classList.remove('active'));
      event.target.classList.add('active');

      if (range === 'all') {{
        chart.dispatchAction({{ type: 'dataZoom', start: 0, end: 100 }});
      }} else if (range === 'covid2020') {{
        focusDates('2020-01-02', '2020-08-31');
      }} else if (range === 'bear2022') {{
        focusDates('2022-01-03', '2022-12-30');
      }} else if (range === 'bull2023_2024') {{
        focusDates('2023-01-03', '2024-07-31');
      }} else if (range === 'recent1y') {{
        const endD = evalDates[evalDates.length - 1];
        const startD = evalDates[Math.max(0, evalDates.length - 250)];
        focusDates(startD, endD);
      }} else if (range === 'recent6m') {{
        const endD = evalDates[evalDates.length - 1];
        const startD = evalDates[Math.max(0, evalDates.length - 125)];
        focusDates(startD, endD);
      }}
    }}

    function focusDates(startDate, endDate) {{
      const startIdx = evalDates.indexOf(startDate) >= 0 ? evalDates.indexOf(startDate) : 0;
      const endIdx = evalDates.indexOf(endDate) >= 0 ? evalDates.indexOf(endDate) : evalDates.length - 1;
      const startPct = (startIdx / evalDates.length) * 100;
      const endPct = (endIdx / evalDates.length) * 100;
      chart.dispatchAction({{ type: 'dataZoom', start: startPct, end: endPct }});
    }}

    function focusTrade(entryDate, exitDate) {{
      const eIdx = evalDates.indexOf(entryDate);
      let sIdx = evalDates.indexOf(exitDate);
      if (sIdx < 0) sIdx = evalDates.length - 1;
      const padStart = Math.max(0, eIdx - 20);
      const padEnd = Math.min(evalDates.length - 1, sIdx + 20);
      focusDates(evalDates[padStart], evalDates[padEnd]);
    }}

    // Initial setup with Mode 1
    currentCalc = calculateAll({init_len}, {init_sig}, {init_dfl}, {init_trs}, currentModel, {init_len_exit});
    updateDOM(currentCalc);
    renderChart(currentCalc);

    window.addEventListener('resize', () => {{ chart.resize(); }});
  </script>
</body>
</html>
"""
    return html

def main():
    args = parse_args()
    symbol = args.symbol
    clean_sym = symbol.replace('^', '').replace('.', '_')
    
    # 1. Fetch data
    data = fetch_data(symbol, args.start, args.end)
    
    # 2. Generate HTML
    len_exit = args.len_exit if args.len_exit is not None else args.len
    html_content = generate_html(data, args.len, args.sig, args.dfl, args.trs, symbol, len_exit, args.model)
    
    # 3. Determine output paths
    if args.out:
        out_name = os.path.basename(args.out)
    elif len_exit != args.len:
        out_name = f"{clean_sym}_Channel_Baseline_Asym_Entry{args.len}_Exit{len_exit}_Optimal_Terminal.html"
    elif args.len == 37:
        out_name = f"{clean_sym}_Channel_Baseline_Optimal_len37_Terminal.html"
    elif args.len == 33 and args.sig == 3 and args.model == "m5":
        out_name = f"{clean_sym}_Channel_Baseline_M5_HighWin_len33_Terminal.html"
    elif args.len == 14 and args.sig == 7 and args.model == "m5":
        out_name = f"{clean_sym}_Channel_Baseline_M5_Momentum_len14_Terminal.html"
    else:
        out_name = f"{clean_sym}_channel_baseline_terminal.html"

    out_tmp = os.path.join(r"D:\Python\_tmp", out_name)
    out_cwd = os.path.abspath(args.out if args.out else out_name)
    
    # Save files
    os.makedirs(os.path.dirname(out_tmp), exist_ok=True)
    with open(out_tmp, "w", encoding="utf-8") as f:
        f.write(html_content)
        
    with open(out_cwd, "w", encoding="utf-8") as f:
        f.write(html_content)
        
    print(f"Saved Terminal HTML to:\n  - {out_tmp}\n  - {out_cwd}")
    
    # 4. Syntax verification with node --check
    scripts = re.findall(r'<script>(.*?)</script>', html_content, re.DOTALL)
    for i, s in enumerate(scripts):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
            tf.write(s)
            temp_path = tf.name
        chk = subprocess.run(["node", "--check", temp_path], capture_output=True, text=True)
        os.remove(temp_path)
        if chk.returncode != 0:
            print(f"Error in script block {i}:", chk.stderr)
            sys.exit(1)
            
    print("Verification passed with 0 errors via node --check!")

if __name__ == "__main__":
    main()
