#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Taiwan Stock / ETF Statement Quantitative Personal & Market Volume Profile (VP) Terminal
Author: Wall Street Institutional PM & Quant Researcher
Focus: Personal vs. Market Volume Profile (VP) distribution across the statement purchase timeframe
"""

import os
import sys
import json
import math
import re
import argparse
import urllib.request
import numpy as np
import pandas as pd
import yfinance as yf

# Force UTF-8 output
sys.stdout.reconfigure(encoding='utf-8')

def parse_statement(csv_path):
    encodings = ['cp950', 'utf-8-sig', 'big5', 'utf-8']
    df_raw = None
    used_enc = None
    for enc in encodings:
        try:
            df_raw = pd.read_csv(csv_path, encoding=enc)
            used_enc = enc
            break
        except Exception:
            continue
    
    if df_raw is None:
        raise ValueError(f"無法解析 CSV 檔案，請檢查檔案編碼: {csv_path}")
    
    # Strip headers
    df_raw.columns = [str(c).strip().replace('\t', '') for c in df_raw.columns]
    
    # Filter trades rows
    df_trades = df_raw[df_raw['成交日期'].astype(str).str.match(r'^\d{4}/\d{2}/\d{2}$', na=False)].copy()
    if len(df_trades) == 0:
        df_trades = df_raw[df_raw['成交日期'].astype(str).str.match(r'^\d{4}-\d{2}-\d{2}$', na=False)].copy()
    
    if len(df_trades) == 0:
        raise ValueError("對帳單中未找到有效的成交明細資料")

    # Clean numeric fields
    for col in ['成交價', '股數', '價金', '手續費', '收付金額', '交易稅']:
        if col in df_trades.columns:
            df_trades[col] = df_trades[col].astype(str).str.replace(',', '').str.strip()
            df_trades[col] = pd.to_numeric(df_trades[col], errors='coerce').fillna(0.0)
    
    # Extract ticker & stock name
    ticker = "0052"
    stock_name = "富邦科技"
    if '股票名稱' in df_trades.columns:
        valid_names = df_trades['股票名稱'].dropna().tolist()
        if valid_names:
            stock_name_raw = str(valid_names[0]).strip().replace('\t', '')
            m = re.search(r'([^(（]+)[(（]([0-9A-Za-z]+)[)）]', stock_name_raw)
            if m:
                stock_name = m.group(1).strip()
                ticker = m.group(2).strip()
            else:
                stock_name = stock_name_raw
    
    if not ticker or ticker == "0052":
        fn = os.path.basename(csv_path)
        m_fn = re.search(r'([0-9]{4,5}[A-Za-z]?)', fn)
        if m_fn:
            ticker = m_fn.group(1).strip()

    df_trades['成交日期'] = df_trades['成交日期'].astype(str).str.replace('-', '/')
    df_trades = df_trades.sort_values(by=['成交日期']).reset_index(drop=True)
    
    return df_trades, ticker, stock_name, used_enc

def fetch_live_quote(ticker):
    """Fetch live quote from TWSE MIS API"""
    try:
        url = f'https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_{ticker}.tw|otc_{ticker}.tw&json=1&delay=0'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            for item in data.get('msgArray', []):
                if item.get('c') == ticker:
                    z = item.get('z')
                    y = item.get('y')
                    h = item.get('h')
                    l = item.get('l')
                    o = item.get('o')
                    px = float(z) if z and z != '-' else (float(y) if y and y != '-' else None)
                    return {
                        'price': px,
                        'yesterday': float(y) if y and y != '-' else None,
                        'high': float(h) if h and h != '-' else None,
                        'low': float(l) if l and l != '-' else None,
                        'open': float(o) if o and o != '-' else None,
                        'name': item.get('n', ticker)
                    }
    except Exception as e:
        print(f"[Warning] TWSE MIS API 查詢失敗: {e}")
    return None

def fetch_market_klines(ticker, date_start, date_end, live_quote=None):
    """Fetch historical raw daily K-lines for the statement purchase timeframe"""
    start_param = date_start.replace('/', '-')
    for symbol_suffix in ['.TW', '.TWO']:
        sym = f"{ticker}{symbol_suffix}"
        try:
            # Download starting from date_start
            df_hist = yf.Ticker(sym).history(start=start_param, auto_adjust=False)
            if len(df_hist) == 0:
                df_hist = yf.Ticker(sym).history(period='1y', auto_adjust=False)
            if len(df_hist) > 0:
                df_hist = df_hist.reset_index()
                df_hist['date_str'] = df_hist['Date'].dt.strftime('%Y/%m/%d')
                
                # Filter strictly by the statement purchase interval
                df_filtered = df_hist[(df_hist['date_str'] >= date_start) & (df_hist['date_str'] <= date_end)].copy()
                
                # If date_end is today or later, check if today needs to be merged
                today_str = pd.Timestamp.now().strftime('%Y/%m/%d')
                if date_end >= today_str and live_quote and live_quote.get('price'):
                    if len(df_filtered) > 0 and df_filtered['date_str'].iloc[-1] == today_str:
                        idx_last = df_filtered.index[-1]
                        if pd.isna(df_filtered.loc[idx_last, 'Close']) or df_filtered.loc[idx_last, 'Close'] == 0:
                            df_filtered.loc[idx_last, 'Close'] = live_quote['price']
                        if live_quote.get('high') and (pd.isna(df_filtered.loc[idx_last, 'High']) or live_quote['high'] > df_filtered.loc[idx_last, 'High']):
                            df_filtered.loc[idx_last, 'High'] = live_quote['high']
                        if live_quote.get('low') and (pd.isna(df_filtered.loc[idx_last, 'Low']) or live_quote['low'] < df_filtered.loc[idx_last, 'Low']):
                            df_filtered.loc[idx_last, 'Low'] = live_quote['low']
                
                return df_filtered
        except Exception:
            continue
    return pd.DataFrame()

def calculate_joint_volume_profile(df_trades, df_market, bin_width=0.25):
    """Calculate synchronized Personal and Market Volume Profile across matching price bins"""
    min_trade_px = df_trades['成交價'].min()
    max_trade_px = df_trades['成交價'].max()
    
    if len(df_market) > 0 and 'Low' in df_market.columns and 'High' in df_market.columns:
        valid_lows = df_market['Low'].dropna()
        valid_highs = df_market['High'].dropna()
        min_px = min(min_trade_px, valid_lows.min() if len(valid_lows) > 0 else min_trade_px)
        max_px = max(max_trade_px, valid_highs.max() if len(valid_highs) > 0 else max_trade_px)
    else:
        min_px = min_trade_px
        max_px = max_trade_px

    min_b = math.floor(min_px * 4.0) / 4.0
    max_b = math.ceil(max_px * 4.0) / 4.0 + bin_width
    bin_edges = np.arange(min_b, max_b + bin_width, bin_width)
    labels = [f"{bin_edges[i]:.2f}-{bin_edges[i+1]:.2f}" for i in range(len(bin_edges)-1)]
    
    # 1. Personal VP
    df_trades['張數'] = df_trades['股數'] / 1000.0
    df_trades['bin'] = pd.cut(df_trades['成交價'], bins=bin_edges, labels=labels, right=False)
    
    vp_personal = df_trades.groupby('bin', observed=False).agg({
        '張數': 'sum',
        '股數': 'sum',
        '價金': 'sum'
    }).reset_index()
    vp_personal['bin_str'] = vp_personal['bin'].astype(str)
    
    total_personal_lots = float(vp_personal['張數'].sum())
    vp_personal['personal_pct'] = np.where(total_personal_lots > 0, vp_personal['張數'] / total_personal_lots * 100.0, 0.0)
    
    # Personal POC
    personal_poc_idx = vp_personal['張數'].idxmax()
    personal_poc_row = vp_personal.iloc[personal_poc_idx]
    personal_poc_info = {
        'label': personal_poc_row['bin_str'],
        'lots': round(float(personal_poc_row['張數']), 2),
        'pct': round(float(personal_poc_row['personal_pct']), 2)
    }

    # 2. Market VP over the exact purchase timeframe
    market_lots_dict = {l: 0.0 for l in labels}
    if len(df_market) > 0:
        for _, r in df_market.iterrows():
            h = r.get('High')
            l = r.get('Low')
            v_shares = r.get('Volume', 0.0)
            if pd.isna(h) or pd.isna(l) or pd.isna(v_shares) or v_shares <= 0:
                continue
            vl = float(v_shares) / 1000.0
            
            if h == l or (h - l) < 1e-4:
                for i in range(len(bin_edges) - 1):
                    if bin_edges[i] <= h < bin_edges[i+1]:
                        market_lots_dict[labels[i]] += vl
                        break
            else:
                tot_ov = 0.0
                ovs = []
                for i in range(len(bin_edges) - 1):
                    b_low = bin_edges[i]
                    b_high = bin_edges[i+1]
                    ov = max(0.0, min(h, b_high) - max(l, b_low))
                    ovs.append(ov)
                    tot_ov += ov
                if tot_ov > 0:
                    for i, ov in enumerate(ovs):
                        if ov > 0:
                            market_lots_dict[labels[i]] += vl * (ov / tot_ov)

    vp_personal['market_lots'] = vp_personal['bin_str'].map(market_lots_dict).astype(float).fillna(0.0)
    total_market_lots = float(vp_personal['market_lots'].sum())
    vp_personal['market_pct'] = np.where(total_market_lots > 0, vp_personal['market_lots'] / total_market_lots * 100.0, 0.0)
    vp_personal['part_rate_pct'] = np.where(vp_personal['market_lots'] > 0, (vp_personal['張數'] / vp_personal['market_lots']) * 100.0, 0.0)

    # Market POC
    market_poc_idx = vp_personal['market_lots'].idxmax()
    market_poc_row = vp_personal.iloc[market_poc_idx]
    market_poc_info = {
        'label': market_poc_row['bin_str'],
        'lots': round(float(market_poc_row['market_lots']), 1),
        'lots_wan': round(float(market_poc_row['market_lots'] / 10000.0), 2),
        'pct': round(float(market_poc_row['market_pct']), 2)
    }

    # Consolidated VP list
    vp_list = []
    cum_p_lots = 0.0
    cum_m_lots = 0.0
    for _, r in vp_personal.iterrows():
        p_lots = round(float(r['張數']), 2)
        m_lots = round(float(r['market_lots']), 1)
        cum_p_lots += p_lots
        cum_m_lots += m_lots
        b_label = r['bin_str']
        
        vp_list.append({
            'bin_label': b_label,
            'personal_lots': p_lots,
            'personal_shares': int(r['股數']),
            'personal_amount': round(float(r['價金']), 2),
            'personal_pct': round(float(r['personal_pct']), 2),
            'market_lots': m_lots,
            'market_lots_wan': round(m_lots / 10000.0, 2),
            'market_pct': round(float(r['market_pct']), 2),
            'part_rate_pct': round(float(r['part_rate_pct']), 4),
            'cum_p_pct': round((cum_p_lots / total_personal_lots * 100.0) if total_personal_lots > 0 else 0.0, 2),
            'is_personal_poc': (b_label == personal_poc_info['label']),
            'is_market_poc': (b_label == market_poc_info['label'])
        })

    return vp_list, personal_poc_info, market_poc_info, total_market_lots

def generate_report_html(df_trades, ticker, stock_name, df_market, live_quote, out_html_path, backup_path=None):
    """Generate dark institutional terminal HTML report with dual Personal & Market Volume Profile"""
    total_trades = len(df_trades)
    total_shares = float(df_trades['股數'].sum())
    total_lots = total_shares / 1000.0
    total_gross = float(df_trades['價金'].sum())
    total_fee = float(df_trades['手續費'].sum())
    total_cost = float(-df_trades['收付金額'].sum())
    avg_net_cost = total_cost / total_shares if total_shares > 0 else 0.0
    avg_gross_cost = total_gross / total_shares if total_shares > 0 else 0.0
    fee_rate = (total_fee / total_gross * 100.0) if total_gross > 0 else 0.0898
    tax_rate = 0.001 if ticker.startswith('00') else 0.003
    
    curr_px = avg_net_cost
    if live_quote and live_quote.get('price'):
        curr_px = live_quote['price']
    else:
        curr_px = float(df_trades['成交價'].iloc[-1])
    
    curr_value = total_shares * curr_px
    unrealized_pl = curr_value - total_cost
    roi_pct = (unrealized_pl / total_cost * 100.0) if total_cost > 0 else 0.0
    gap_pct = ((curr_px - avg_net_cost) / avg_net_cost * 100.0) if avg_net_cost > 0 else 0.0
    breakeven_gain_pct = ((avg_net_cost - curr_px) / curr_px * 100.0) if curr_px > 0 else 0.0
    breakeven_price = total_cost / (total_shares * (1.0 - (fee_rate / 100.0) - tax_rate)) if total_shares > 0 else avg_net_cost
    
    date_start = df_trades['成交日期'].iloc[0]
    date_end = df_trades['成交日期'].iloc[-1]
    
    # Calculate Synchronized Personal and Market Volume Profile
    vp_list, personal_poc, market_poc, total_market_lots = calculate_joint_volume_profile(df_trades, df_market, bin_width=0.25)
    overall_part_rate = (total_lots / total_market_lots * 100.0) if total_market_lots > 0 else 0.0
    
    # Prepare bundle JSON
    bundle_data = {
        'summary': {
            'ticker': ticker,
            'stock_name': stock_name,
            'total_shares': int(total_shares),
            'total_lots': round(total_lots, 1),
            'total_net_paid': round(total_cost, 0),
            'total_fee': round(total_fee, 0),
            'fee_rate': round(fee_rate, 4),
            'avg_net_px': round(avg_net_cost, 4),
            'avg_gross_px': round(avg_gross_cost, 4),
            'breakeven_px': round(breakeven_price, 4),
            'current_price': round(curr_px, 2),
            'current_value': round(curr_value, 0),
            'unrealized_pl': round(unrealized_pl, 0),
            'roi_pct': round(roi_pct, 2),
            'gap_pct': round(gap_pct, 2),
            'breakeven_gain_pct': round(breakeven_gain_pct, 2),
            'trades_count': total_trades,
            'date_start': date_start,
            'date_end': date_end,
            'total_market_lots': round(total_market_lots, 1),
            'total_market_lots_wan': round(total_market_lots / 10000.0, 2),
            'overall_part_rate': round(overall_part_rate, 4)
        },
        'personal_poc': personal_poc,
        'market_poc': market_poc,
        'vp': vp_list
    }
    bundle_json_str = json.dumps(bundle_data, ensure_ascii=False)

    # 1. Generate VP Distribution Summary Table Rows (Personal vs Market Comparison)
    vp_table_rows = []
    for item in reversed(vp_list):
        if item['personal_lots'] == 0 and item['market_lots'] == 0:
            continue
        is_p_poc = item['is_personal_poc']
        is_m_poc = item['is_market_poc']
        
        row_style = ''
        if is_p_poc:
            row_style = 'background: rgba(236, 72, 153, 0.12); font-weight: 700;'
        elif is_m_poc:
            row_style = 'background: rgba(245, 158, 11, 0.12); font-weight: 700;'
            
        badges = []
        if is_p_poc:
            badges.append('<span class="badge-poc-personal">★ 個人 POC</span>')
        if is_m_poc:
            badges.append('<span class="badge-poc-market">★ 市場 POC</span>')
        badges_html = " ".join(badges)

        vp_table_rows.append(f"""
        <tr style="{row_style}">
            <td style="font-family:monospace; color:{'#ec4899' if is_p_poc else ('#f59e0b' if is_m_poc else '#f1f5f9')};">{item['bin_label']} {badges_html}</td>
            <td style="text-align:right; font-weight:700; color:{'#ec4899' if is_p_poc else 'var(--twse-blue)'};">{item['personal_lots']:.1f} 張</td>
            <td style="text-align:right; font-weight:600; color:#f8fafc;">{item['personal_pct']:.2f}%</td>
            <td style="text-align:right; font-family:monospace; color:#cbd5e1;">NT${int(item['personal_amount']):,}</td>
            <td style="text-align:right; font-family:monospace; color:{'#f59e0b' if is_m_poc else 'var(--text-muted)'}; font-weight:{'700' if is_m_poc else 'normal'};">{item['market_lots_wan']:.2f} 萬張 ({int(item['market_lots']):,}張)</td>
            <td style="text-align:right; font-weight:600; color:{'#f59e0b' if is_m_poc else '#94a3b8'};">{item['market_pct']:.2f}%</td>
            <td style="text-align:right; font-family:monospace; color:var(--accent-cyan);">{item['part_rate_pct']:.4f}%</td>
        </tr>
        """)
    vp_tbody_html = "".join(vp_table_rows)

    # Color definitions
    pnl_color = "var(--red-bull)" if unrealized_pl >= 0 else "var(--green-bear)"
    gap_color = "var(--red-bull)" if gap_pct >= 0 else "var(--green-bear)"
    pnl_sign = "+" if unrealized_pl >= 0 else ""

    html_content = f"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{stock_name} ({ticker}) - 對帳單購買區間個人 vs 全市場價量分布 (Volume Profile) 終端報告</title>
    <!-- Dual CDN for ECharts -->
    <script src="https://cdnjs.cloudflare.com/ajax/libs/echarts/5.5.0/echarts.min.js"></script>
    <script>
        if (typeof echarts === 'undefined') {{
            document.write('<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"><\\/script>');
        }}
    </script>
    <style>
        :root {{
            --bg-base: #070b12;
            --bg-card: #0d1522;
            --bg-card-hover: #131e31;
            --border-color: #1e293b;
            --border-glow: rgba(56, 189, 248, 0.25);
            --text-main: #f1f5f9;
            --text-muted: #94a3b8;
            --text-dim: #64748b;
            --twse-blue: #38bdf8;
            --tpex-amber: #f59e0b;
            --red-bull: #ef4444;
            --green-bear: #10b981;
            --accent-pink: #ec4899;
            --accent-cyan: #06b6d4;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            background-color: var(--bg-base);
            color: var(--text-main);
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang TC", "Microsoft JhengHei", sans-serif;
            line-height: 1.5;
            padding: 24px;
            min-height: 100vh;
        }}
        .container {{ max-width: 1640px; margin: 0 auto; }}
        
        /* Terminal Header */
        .terminal-header {{
            background: linear-gradient(135deg, #0d1522 0%, #17253b 100%);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 24px 28px;
            margin-bottom: 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.4);
        }}
        .header-title-group h1 {{
            font-size: 26px;
            font-weight: 800;
            letter-spacing: -0.5px;
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 8px;
        }}
        .badge-etf {{
            background: rgba(56, 189, 248, 0.15);
            color: var(--twse-blue);
            font-size: 13px;
            padding: 4px 10px;
            border-radius: 6px;
            border: 1px solid rgba(56, 189, 248, 0.3);
            font-weight: 600;
        }}
        .header-subtitle {{
            color: var(--text-muted);
            font-size: 14px;
            display: flex;
            gap: 16px;
            flex-wrap: wrap;
        }}
        .header-tags {{
            display: flex;
            gap: 10px;
            align-items: center;
        }}
        .tag-pill {{
            background: rgba(56, 189, 248, 0.12);
            color: var(--twse-blue);
            border: 1px solid rgba(56, 189, 248, 0.3);
            padding: 6px 14px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: 600;
            display: flex;
            align-items: center;
            gap: 6px;
        }}
        .tag-pill::before {{
            content: "";
            width: 8px;
            height: 8px;
            background: var(--twse-blue);
            border-radius: 50%;
            display: inline-block;
            box-shadow: 0 0 8px var(--twse-blue);
        }}

        /* Telemetry Cards */
        .telemetry-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(215px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        .telemetry-card {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 18px 20px;
            transition: all 0.2s ease;
        }}
        .telemetry-card:hover {{
            border-color: var(--border-glow);
            transform: translateY(-2px);
        }}
        .card-label {{
            font-size: 13px;
            color: var(--text-muted);
            margin-bottom: 8px;
            display: flex;
            justify-content: space-between;
        }}
        .card-value {{
            font-size: 24px;
            font-weight: 800;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, monospace;
            margin-bottom: 4px;
        }}
        .card-subtext {{
            font-size: 12px;
            color: var(--text-dim);
        }}

        /* Chart Panel */
        .chart-panel {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 4px 16px rgba(0,0,0,0.3);
        }}
        .chart-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 18px;
            border-bottom: 1px solid rgba(255,255,255,0.05);
            padding-bottom: 14px;
        }}
        .chart-title {{
            font-size: 18px;
            font-weight: 700;
            display: flex;
            align-items: center;
            gap: 8px;
            color: #e2e8f0;
        }}
        .chart-desc {{
            font-size: 13px;
            color: var(--text-muted);
        }}

        /* Tables */
        .table-panel {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 24px;
        }}
        .table-responsive {{
            max-height: 600px;
            overflow-y: auto;
            border: 1px solid #1e293b;
            border-radius: 8px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            text-align: left;
        }}
        th {{
            background: #111a2a;
            color: var(--text-muted);
            padding: 12px 14px;
            font-weight: 600;
            position: sticky;
            top: 0;
            z-index: 10;
            border-bottom: 1px solid #2d3748;
        }}
        td {{
            padding: 10px 14px;
            border-bottom: 1px solid rgba(255,255,255,0.04);
        }}
        tr:hover td {{
            background: rgba(255,255,255,0.02);
        }}
        .badge-poc-personal {{
            background: rgba(236, 72, 153, 0.2);
            color: var(--accent-pink);
            border: 1px solid rgba(236, 72, 153, 0.4);
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 700;
            margin-left: 6px;
        }}
        .badge-poc-market {{
            background: rgba(245, 158, 11, 0.2);
            color: var(--tpex-amber);
            border: 1px solid rgba(245, 158, 11, 0.4);
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 700;
            margin-left: 6px;
        }}

        /* Scrollbar */
        ::-webkit-scrollbar {{ width: 6px; height: 6px; }}
        ::-webkit-scrollbar-track {{ background: #0b111c; }}
        ::-webkit-scrollbar-thumb {{ background: #1e293b; border-radius: 3px; }}
        ::-webkit-scrollbar-thumb:hover {{ background: #334155; }}
    </style>
</head>
<body>
<div class="container">
    <!-- Header -->
    <header class="terminal-header">
        <div class="header-title-group">
            <h1>
                <span>{stock_name} ({ticker})</span>
                <span class="badge-etf">對帳單個人 vs 全市場價量分布 (Volume Profile) 終端</span>
            </h1>
            <div class="header-subtitle">
                <span><strong>建倉購買區間：</strong>{date_start} ~ {date_end}</span>
                <span>•</span>
                <span><strong>累計成交筆數：</strong>{total_trades} 筆 (純買進累積)</span>
                <span>•</span>
                <span><strong>市場同期交易量：</strong>全市場該區間成交 {bundle_data['summary']['total_market_lots_wan']} 萬張 ({int(total_market_lots):,} 張)</span>
                <span>•</span>
                <span><strong>最新證交所市價：</strong>NT${curr_px:.2f}</span>
            </div>
        </div>
        <div class="header-tags">
            <span class="tag-pill">個人建倉 vs 全市場籌碼微結構雙向映射</span>
        </div>
    </header>

    <!-- Telemetry Cards (Now including 總持倉目前市值) -->
    <section class="telemetry-grid">
        <div class="telemetry-card card-shares">
            <div class="card-label">
                <span>個人累計持股部位</span>
                <span>{total_trades} 筆買進</span>
            </div>
            <div class="card-value" style="color: var(--twse-blue);">
                {total_lots:.1f} <span style="font-size:15px; color:var(--text-muted);">張</span>
            </div>
            <div class="card-subtext">
                共 {int(total_shares):,} 股 (市場佔比 {bundle_data['summary']['overall_part_rate']:.4f}%)
            </div>
        </div>

        <div class="telemetry-card card-cost">
            <div class="card-label">
                <span>累計總投入成本</span>
                <span>含手續費</span>
            </div>
            <div class="card-value" style="color: #cbd5e1;">
                NT${int(total_cost):,}
            </div>
            <div class="card-subtext">
                手續費支出 NT${int(total_fee):,} (實質費率 {fee_rate:.4f}%)
            </div>
        </div>

        <div class="telemetry-card card-market-val">
            <div class="card-label">
                <span>總持倉目前市值</span>
                <span>即時變現價值</span>
            </div>
            <div class="card-value" style="color: #38bdf8;">
                NT${int(curr_value):,}
            </div>
            <div class="card-subtext">
                以現價 NT${curr_px:.2f} 評價 (共 {total_lots:.1f} 張)
            </div>
        </div>

        <div class="telemetry-card card-avg">
            <div class="card-label">
                <span>持股平均成本 (VWAP)</span>
                <span>損益兩平點</span>
            </div>
            <div class="card-value" style="color: #fbbf24;">
                NT${avg_net_cost:.2f}
            </div>
            <div class="card-subtext">
                損益兩平價 NT${breakeven_price:.2f} (計入交易稅費)
            </div>
        </div>

        <div class="telemetry-card card-gap">
            <div class="card-label">
                <span>現價與均價差距幅度</span>
                <span>目前折溢價 (Bias)</span>
            </div>
            <div class="card-value" style="color: {gap_color};">
                {gap_pct:+.2f}%
            </div>
            <div class="card-subtext">
                {'現價高於成本（處於獲利狀態）' if gap_pct >= 0 else f'現價回本所需漲幅 <strong style="color:var(--twse-blue);">+{breakeven_gain_pct:.2f}%</strong>'}
            </div>
        </div>

        <div class="telemetry-card card-loss">
            <div class="card-label">
                <span>未實現損益 (浮動盈虧)</span>
                <span>Float PnL</span>
            </div>
            <div class="card-value" style="color: {pnl_color};">
                NT${pnl_sign}{int(unrealized_pl):,}
            </div>
            <div class="card-subtext">
                總報酬率 <strong style="color:{pnl_color};">{roi_pct:+.2f}%</strong>
            </div>
        </div>

        <div class="telemetry-card card-poc">
            <div class="card-label">
                <span>個人 vs 市場控制點 (POC)</span>
                <span>最大重倉對比</span>
            </div>
            <div class="card-value" style="font-size:18px; display:flex; gap:8px; align-items:baseline;">
                <span style="color:#ec4899;">個人 {personal_poc['label']}</span>
                <span style="color:#f59e0b; font-size:14px;">/ 市場 {market_poc['label']}</span>
            </div>
            <div class="card-subtext">
                個人重倉 {personal_poc['lots']}張 ({personal_poc['pct']}%) • 市場該區成 {market_poc['lots_wan']}萬張 ({market_poc['pct']}%)
            </div>
        </div>
    </section>

    <!-- The Dual Core Chart: Personal vs Market Volume Profile (VP) -->
    <section class="chart-panel">
        <div class="chart-header">
            <div>
                <div class="chart-title">
                    <span>📊 對帳單購買區間：個人買進 vs 全市場價量分布圖 (Volume Profile)</span>
                </div>
                <div class="chart-desc">
                    雙軸疊加對比：背景寬柱為對帳單購買區間 ({date_start} ~ {date_end}) 全市場總成交量（單位：萬張，琥珀金為市場 POC），前景亮柱為個人實際買進部位（單位：張，粉紅柱為個人 POC）。黃色虛線為持股均價，{'紅色實線為最新現價' if curr_px >= avg_net_cost else '綠色實線為最新現價'}
                </div>
            </div>
        </div>
        <div id="chart-vp" style="width: 100%; height: 600px;"></div>
    </section>

    <!-- VP Distribution Summary Table -->
    <section class="table-panel">
        <div class="chart-header">
            <div>
                <div class="chart-title">
                    <span>📐 價量分布 (Volume Profile) 個人 vs 全市場分箱數據對照表</span>
                </div>
                <div class="chart-desc">
                    按價格由高至低排列，精確對比同期全市場在各價階的總吞吐量、佔比，與個人的建倉張數、金額與市場參與率 (%)
                </div>
            </div>
        </div>
        <div class="table-responsive">
            <table>
                <thead>
                    <tr>
                        <th>價格分箱區間 (NT$)</th>
                        <th style="text-align:right;">個人建倉張數</th>
                        <th style="text-align:right;">個人部位佔比 (%)</th>
                        <th style="text-align:right;">個人投入價金 (NT$)</th>
                        <th style="text-align:right;">全市場同期成交量</th>
                        <th style="text-align:right;">全市場佔比 (%)</th>
                        <th style="text-align:right;">個人佔市場比重 (%)</th>
                    </tr>
                </thead>
                <tbody>
                    {vp_tbody_html}
                </tbody>
            </table>
        </div>
    </section>
</div>

<!-- Scripts -->
<script>
    const bundleData = {bundle_json_str};
    const summary = bundleData.summary;
    const vpData = bundleData.vp;
    const pPoc = bundleData.personal_poc;
    const mPoc = bundleData.market_poc;

    // ==========================================
    // Core Chart: Personal vs Market Volume Profile (VP)
    // ==========================================
    const chartVp = echarts.init(document.getElementById('chart-vp'));
    const vpLabels = vpData.map(d => d.bin_label);
    const personalLots = vpData.map(d => d.personal_lots);
    const marketLotsWan = vpData.map(d => d.market_lots_wan);

    const vpOption = {{
        backgroundColor: 'transparent',
        legend: {{
            data: ['全市場總成交量 (萬張)', '個人累積買進 (張)'],
            textStyle: {{ color: '#cbd5e1', fontSize: 13 }},
            top: 5,
            right: '8%'
        }},
        tooltip: {{
            trigger: 'axis',
            axisPointer: {{ type: 'shadow' }},
            backgroundColor: '#0f172a',
            borderColor: '#334155',
            textStyle: {{ color: '#f1f5f9' }},
            formatter: function(params) {{
                const pIndex = params[0].dataIndex;
                const item = vpData[pIndex];
                
                let pBadge = item.is_personal_poc ? '<span style="color:#ec4899;font-weight:700;"> [★ 個人 POC]</span>' : '';
                let mBadge = item.is_market_poc ? '<span style="color:#f59e0b;font-weight:700;"> [★ 市場 POC]</span>' : '';

                return '<div style="font-size:14px; font-weight:700; margin-bottom:6px; color:#f8fafc; border-bottom:1px solid #334155; padding-bottom:4px;">' +
                       '價格區間: ' + item.bin_label + ' 元' + pBadge + mBadge + '</div>' +
                       '<div style="color:#38bdf8; margin-bottom:3px;">● 個人買進: <b>' + item.personal_lots + ' 張</b> (' + item.personal_pct + '%) | 金額: NT$' + Number(item.personal_amount).toLocaleString() + '</div>' +
                       '<div style="color:#94a3b8; margin-bottom:3px;">● 全市場成交: <b>' + item.market_lots_wan + ' 萬張</b> (' + Number(item.market_lots).toLocaleString() + '張, ' + item.market_pct + '%)</div>' +
                       '<div style="color:#06b6d4; font-size:12px;">● 個人買進佔全市場比重: <b>' + item.part_rate_pct + '%</b></div>';
            }}
        }},
        grid: {{ top: 45, bottom: 40, left: '10%', right: '10%' }},
        xAxis: [
            {{
                type: 'value',
                name: '個人買進 (張)',
                nameTextStyle: {{ color: '#38bdf8' }},
                position: 'bottom',
                axisLabel: {{ color: '#38bdf8', formatter: '{{value}} 張' }},
                splitLine: {{ lineStyle: {{ color: '#1e293b' }} }}
            }},
            {{
                type: 'value',
                name: '全市場成交 (萬張)',
                nameTextStyle: {{ color: '#94a3b8' }},
                position: 'top',
                axisLabel: {{ color: '#94a3b8', formatter: '{{value}} 萬張' }},
                splitLine: {{ show: false }}
            }}
        ],
        yAxis: {{
            type: 'category',
            data: vpLabels,
            axisLabel: {{ color: '#cbd5e1', fontSize: 12 }},
            axisLine: {{ lineStyle: {{ color: '#334155' }} }}
        }},
        series: [
            {{
                name: '全市場總成交量 (萬張)',
                type: 'bar',
                xAxisIndex: 1,
                barWidth: '70%',
                data: marketLotsWan.map((v, i) => {{
                    const isM = vpData[i].is_market_poc;
                    return {{
                        value: v,
                        itemStyle: {{
                            color: isM ? 'rgba(245, 158, 11, 0.28)' : 'rgba(56, 189, 248, 0.12)',
                            borderColor: isM ? '#f59e0b' : 'rgba(56, 189, 248, 0.25)',
                            borderWidth: isM ? 1.5 : 1,
                            borderRadius: [0, 4, 4, 0]
                        }}
                    }};
                }}),
                z: 1
            }},
            {{
                name: '個人累積買進 (張)',
                type: 'bar',
                xAxisIndex: 0,
                barWidth: '40%',
                data: personalLots.map((v, i) => {{
                    const isP = vpData[i].is_personal_poc;
                    return {{
                        value: v,
                        itemStyle: {{
                            color: isP ? '#ec4899' : (v > 20 ? '#38bdf8' : (v > 0 ? '#0284c7' : 'transparent')),
                            borderRadius: [0, 5, 5, 0],
                            shadowBlur: isP ? 10 : 0,
                            shadowColor: 'rgba(236, 72, 153, 0.8)'
                        }}
                    }};
                }}),
                label: {{
                    show: true,
                    position: 'right',
                    formatter: function(params) {{
                        return params.value > 0 ? params.value + '張' : '';
                    }},
                    color: '#f1f5f9',
                    fontSize: 11,
                    fontWeight: 600
                }},
                markLine: {{
                    symbol: 'none',
                    data: [
                        {{
                            name: '持股均價',
                            yAxis: vpLabels.find(l => {{
                                const parts = l.split('-').map(Number);
                                return summary.avg_net_px >= parts[0] && summary.avg_net_px < parts[1];
                            }}) || vpLabels[Math.floor(vpLabels.length * 0.5)],
                            lineStyle: {{ color: '#fbbf24', width: 2, type: 'dashed' }},
                            label: {{ formatter: '持股均價 NT$' + summary.avg_net_px.toFixed(2), position: 'insideEndTop', color: '#fbbf24' }}
                        }},
                        {{
                            name: '目前市價',
                            yAxis: vpLabels.find(l => {{
                                const parts = l.split('-').map(Number);
                                return summary.current_price >= parts[0] && summary.current_price < parts[1];
                            }}) || vpLabels[vpLabels.length - 1],
                            lineStyle: {{ color: summary.current_price >= summary.avg_net_px ? '#ef4444' : '#10b981', width: 2, type: 'solid' }},
                            label: {{ formatter: '目前現價 NT$' + summary.current_price.toFixed(2), position: 'insideEndBottom', color: summary.current_price >= summary.avg_net_px ? '#ef4444' : '#10b981' }}
                        }}
                    ]
                }},
                z: 2
            }}
        ]
    }};
    chartVp.setOption(vpOption);

    // Responsive resize
    window.addEventListener('resize', () => {{
        chartVp.resize();
    }});
</script>
</body>
</html>
"""

    with open(out_html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"[Success] 對帳單 HTML 分析報告已輸出至: {out_html_path}")

    if backup_path:
        with open(backup_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        print(f"[Success] 備份報告已輸出至: {backup_path}")

    return out_html_path

def main():
    parser = argparse.ArgumentParser(description="台灣股市券商對帳單個人 vs 全市場價量分布圖 (Volume Profile) 終端")
    parser.add_argument("csv_path", nargs="?", default=r"D:\Python\_tmp\0052_20261127.csv", help="對帳單 CSV 檔案路徑")
    parser.add_argument("--out", help="HTML 報告輸出路徑")
    parser.add_argument("--backup", help="HTML 報告備份路徑")
    args = parser.parse_args()

    csv_path = args.csv_path
    if not os.path.isabs(csv_path):
        csv_path = os.path.abspath(csv_path)

    if not os.path.exists(csv_path):
        print(f"[Error] 找不到對帳單檔案: {csv_path}")
        sys.exit(1)

    print(f"============================================================")
    print(f"對帳單個人 vs 市場價量分布 (VP) 終端正在啟動...")
    print(f"輸入對帳單: {csv_path}")
    print(f"============================================================")

    # 1. Parse statement
    df_trades, ticker, stock_name, used_enc = parse_statement(csv_path)
    date_start = df_trades['成交日期'].iloc[0]
    date_end = df_trades['成交日期'].iloc[-1]
    print(f"[1/4] 解析成功 (編碼: {used_enc})! 標的: {stock_name} ({ticker}), 總筆數: {len(df_trades)} 筆")
    print(f"      對帳單購買區間: {date_start} ~ {date_end}")

    # 2. Fetch live quote
    print(f"[2/4] 正在連線台灣證券交易所 MIS API 取得即時行情...")
    live_quote = fetch_live_quote(ticker)
    if live_quote and live_quote.get('price'):
        print(f"      TWSE 即時報價成功: {stock_name} 現價 NT${live_quote['price']:.2f}")
    else:
        print(f"      TWSE 即時報價未返回，轉為對帳單最新交易價推算。")

    # 3. Fetch market klines over the statement timeframe
    print(f"[3/4] 正在抓取全市場同期歷史 K 線與成交量能...")
    df_market = fetch_market_klines(ticker, date_start, date_end, live_quote)
    print(f"      全市場同期日 K 線抓取完成，共 {len(df_market)} 根交易日資料。")

    # 4. Generate HTML report
    print(f"[4/4] 正在渲染個人 vs 全市場價量分布圖 (VP) 終端報告...")
    out_dir = r"D:\Python\_tmp"
    if not os.path.exists(out_dir):
        out_dir = os.path.dirname(csv_path)

    default_out_html = os.path.join(out_dir, f"{ticker}_Statement_Quant_Analysis_Report.html")
    default_backup_html = os.path.join(r"C:\Users\Anu\orca\projects\stock", f"{ticker}_Statement_Quant_Analysis_Report.html")

    out_path = args.out or default_out_html
    backup_path = args.backup or default_backup_html

    generate_report_html(df_trades, ticker, stock_name, df_market, live_quote, out_path, backup_path)
    print(f"============================================================")
    print(f"個人 vs 全市場價量分布 (VP) 分析完成！")
    print(f"============================================================")

if __name__ == '__main__':
    main()
