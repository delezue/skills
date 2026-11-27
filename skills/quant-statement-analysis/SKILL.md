---
name: quant-statement-analysis
description: >-
  專門且獨立針對「台灣證券商對帳單 CSV（如 00400A、00685L、00631L、0052、2330 等任意台股或 ETF 成交對帳單）」進行量化微結構分析之專屬技能。
  與 moomoo OpenD、MoneyDJ 等其他看盤技能完全獨立解耦。串接台灣證券交易所 MIS 即時 API 與同期全市場日K線量價，精算：
  (1) 對帳單購買時間區間之「個人買進 vs 全市場價量分布圖 (Volume Profile, VP)」雙軸疊加對比，精確對照個人 POC 控制點與市場 POC 控制點；
  (2) 總持倉目前市值、持股平均成本 (VWAP)、損益兩平價與現價差距幅度 (Bias % 乖離率與回本所需漲幅)；
  (3) 總報酬盈虧 (未實現損益、報酬率 %、手續費微結構)；
  (4) 價量分布 (Volume Profile) 個人 vs 全市場分箱數據對照表（含各價階全市場成交量、市場佔比、個人建倉張數、金額與市場參與率 %）。
  輸出通過 node --check 驗證之深色機構級 ECharts HTML 看盤報表。當使用者提供對帳單 CSV 檔案（如 D:\Python\_tmp\*.csv）、要求分析個人對帳單、價量分佈圖 (VP)、市場價量分析、總持倉目前市值、持股均價與現價差距、未實現損益時自動單獨觸發。
argument-hint: "<對帳單 CSV 路徑> [--out <輸出 HTML 路徑>] [--backup <備份 HTML 路徑>]"
---

# 台灣股市券商對帳單購買區間個人 vs 全市場價量分布圖 (Volume Profile) 專屬終端 (`quant-statement-analysis`)

> [!IMPORTANT]
> **微結構雙向映射與資產總覽原則 (Personal vs. Market Microstructure & Asset Valuation)**：
> 本技能嚴格且專一地聚焦於**「個人買進價量分布圖 (Personal VP)」與「對帳單購買區間的全市場價量分布 (Market VP)」之雙向映射對比**，並獨立呈現**「總持倉目前市值」**與資產盈虧。
> * **全市場同期籌碼山 (Market VP)**：自動抓取對帳單首筆建倉日至最新交易日之全市場日 K 線量價，以連續切片演算法精算各價位區間的市場總吞吐量與**市場籌碼控制點 (Market POC)**。
> * **個人持倉足跡 (Personal VP)**：精算個人在各價位區間（0.25元分箱）之實際建倉張數、金額與部位佔比，標示**個人籌碼控制點 (Personal POC)**。
> * **總持倉目前市值 (Current Market Value)**：以證交所即時最新市價，精算個人所有持股之真實可變現資產總值。
> * **雙軸 ECharts 沉浸式疊加**：背景寬柱展示全市場總成交量能底色（萬張），前景亮柱展示個人部位建倉規模（張）。
> * **市場參與率 (Participation Rate %)**：精算個人部位在該價位區間佔全市場成交量之比率。

---

## 核心產出結構

1. **頂部 HUD 即時數據列 (Telemetry Cards)**：
   * 個人累計持股部位 (張數 / 股數，以及佔全市場同期總成交量之百分比)
   * 累計總投入成本 (含折讓後實付手續費)
   * **總持倉目前市值 (即時變現資產總值)** ⭐
   * 持股平均成本 (Net VWAP) 與損益兩平價
   * 現價與均價差距幅度 (Bias % 乖離率與回本/防守空間)
   * 未實現損益 (浮動盈虧金額與總報酬率 %)
   * 個人 vs 市場籌碼控制點 (Personal POC vs Market POC 對照)
2. **核心圖表：個人 vs 全市場價量分布圖 (Volume Profile, VP)**：
   * 雙 X 軸 (Dual X-Axis) 橫向條狀圖，高度 600px 沉浸式呈現。
   * 背景寬柱為全市場同期累積總成交量（單位：萬張，琥珀金標記市場 POC）。
   * 前景實體柱為個人實際買進部位（單位：張，粉紅柱標記個人 POC）。
   * 黃色虛線標示個人持股均價，綠/紅實線標示證交所最新現價。
3. **價量分布 (Volume Profile) 個人 vs 全市場分箱數據對照表**：
   * 價格由高至低完整列出各價階之個人建倉張數、個人部位佔比、投入金額、全市場同期成交量（萬張）、全市場佔比與個人佔市場比重 (%)。

---

## 執行指令 (Workflow Execution)

```powershell
python "C:\Users\Anu\.gemini\config\skills\quant-statement-analysis\scripts\analyze_statement.py" "<對帳單 CSV 路徑>" [--out "<輸出 HTML 路徑>"] [--backup "<備份 HTML 路徑>"]
```
