# Antigravity Quant Skills Library (量化技能庫)

此倉庫專門存放 Google Antigravity (AGY) 量化交易與分析相關之專業 Skills。

## 📦 已收錄技能清單

### 1. [`skills/quant-iwy-lead`](skills/quant-iwy-lead/)
- **名稱**：IWY 美股巨頭領先指標量化系統 (ZLEMA-BBI 13/21/34/55)
- **標的**：^TWII (台股加權指數) / 台股正二 (00685L) / 美股 IWY
- **核心邏輯**：利用美股凌晨 04:00 收盤確定訊號與台股上午 09:00 開盤之間的 5 小時時間差，實現嚴格 100% 因果時序、零未來函數之 Open-to-Open 實盤操作。
- **實盤回測成效 (^TWII 2023-10-01 ~ 2026-10-08)**：
  - 累積總報酬：**+218.39%** (同期大盤死抱 +197.83%)
  - 超額報酬 (Alpha)：**+20.56%**
  - 勝率：**66.2%** (51勝 / 26負)
  - 盈虧比：**3.94**
  - 最大回撤：**-7.49%** (大盤最大回撤 -28.69%)

### 2. [`skills/quant-ehlers-reclaim`](skills/quant-ehlers-reclaim/)
- **名稱**：Adaptive Ehlers Percentile Reclaim (方案 B 1.0x 黃金參數純現貨階梯防守/停利量化系統)
- **標的**：^TWII (台股加權指數) / 0050 / 美股科技 (QQQ, SMH) / 權值股 (TSM)
- **核心技術**：台股黃金最佳參數（volLen=12, ehlersMom=12, pctLen=40, lowerMult=0.8, exitWeight=0.6）+ 波動率自適應 EMA + 非線性 Ehlers 動量距離濾波 (TrendMA) + 75% Nearest-Rank 動態通道 + 破底翻站回下軌進場 + 階梯式鎖利線 (0.6×TrendMA + 0.4×LowerBand)。
- **實盤回測成效 (^TWII 過去 3 年 2023-10-01 ~ 2026-10-08，純現貨零槓桿)**：
  - 累積總報酬：**+220.99%** (同期大盤死抱 +201.54%，超額報酬 Alpha **+19.45%**)
  - 最大回撤：**-13.55%** (大盤最大回撤 **-28.69%**，回撤深度大幅削減超過一半 -52.8%)
  - 卡瑪比率 (Calmar)：**16.30** (大盤 7.02，風險調整後績效為大盤的 2.3 倍 +132%)
  - 夏普比率 (Sharpe)：**2.36** (大盤 1.84)
  - 勝率：**57.9%** (11勝 / 8負)，獲利因子 (Profit Factor)：**8.12**，總交易僅 19 筆
- **全週期歷史跨期驗證 (^TWII 2023-01-01 ~ 2026-10-08)**：
  - 累積總報酬：**+266.44%** (大盤 +248.81%，零槓桿完勝大盤)
  - 最大回撤：**-13.55%**，卡瑪比率：**19.66** (大盤 8.67)

### 3. [`skills/barchart-gamma-exposure`](skills/barchart-gamma-exposure/)
- **名稱**：Barchart Gamma Exposure (GEX) 關鍵價位爬蟲
- **標的**：美股個股 / ETF（TSM、NVDA、SPY、QQQ…）
- **輸出**：日期、股價、漲跌幅、gamma flip point、put wall、call wall（文字或 `--json`）
- **技術**：Barchart 有 AWS WAF JavaScript challenge，一般 HTTP 只拿到 202 空頁 → 以 Node + Playwright Chromium headless 讀取渲染後頁面。
- **範例 (TSM, 10/12/26)**：股價 444.35 (-1.98%)、gamma flip 435.41、put wall 420.00、call wall 450.00

### 4. [`skills/fund-realtime-estimate`](skills/fund-realtime-estimate/)
- **名稱**：基金即時預估（台股基金盤中漲跌推估）
- **標的**：台股基金（預設台科、大壩、奔騰、復華、鴻運、台運籌、路伯邁、元大，清單在 `config.json`）
- **流程**：MoneyDJ 前 10 大持股（名稱+比例）→ TWSE/TPEX 開放資料名稱對代號 → Fugle 即時報價 → Σ(權重 × 漲跌幅) 推估基金漲跌，附覆蓋率、放大值（推估 ÷ 覆蓋率）與加權指數對照，輸出 HTML 報表（台股紅漲綠跌）。
- **需求**：`pip install requests beautifulsoup4 fugle-marketdata`，Fugle API key 放環境變數 `FUGLE_API_KEY` 或 skill 資料夾的 `fugle_api_key.txt`（已 gitignore）。
- **範例 (2026-10-16 11:00 盤中)**：加權 +0.68%；奔騰 +0.96%、復華 +0.94%、元大 +0.09%；前 10 大覆蓋率 48.6%～72.2%。

### 5. [`skills/cnyes-fund-zlema-viewer`](skills/cnyes-fund-zlema-viewer/)
- **名稱**：鉅亨基金 ZLEMA 看盤工具（含相對加權指數強弱）
- **輸入**：鉅亨基金代號（`A36004`、`A1rqsDL`）或 fund.cnyes.com 基金網址
- **資料**：anuefund NavHIS 一次抓成立以來全部淨值 → 本地 SQLite，之後只用 cnyes 分頁 API 補最新；自動對應 cnyes 代號與 anue FundID；去掉早期逐日曆天補值的假日資料。
- **指標**：ZLEMA 13/21/55/200（SMA 起始，與 TradingView / pandas_ta 驗算一致）、距今年高點、ZLEMA13 乖離（歷史 P5/P95）、相對加權指數強弱（基金含息總報酬 vs 證交所發行量加權股價報酬指數 2020 年起；20/60/120/250 日超額報酬、Mansfield RS、60 日 β）。
- **輸出**：ECharts 五層同步互動看盤 HTML（區間切換、均線開關、游標讀值、深淺色、台股紅漲綠跌）。
- **需求**：`pip install requests`；本地資料庫 `data/fund_nav.db` 不上傳，第一次執行自動建立（大盤含息指數約 1 分鐘，之後每次數秒）。
- **範例 (A36004 安聯台灣科技，2026-10-15)**：淨值 781.99（-6.60%）、距今年高點 -11.20%、ZLEMA13 乖離 -6.18%、相對大盤 250 日 +92.4pp、Mansfield RS +8.3%、β60 1.50。

### 6. [`skills/goodinfo-margin-maintenance`](skills/goodinfo-margin-maintenance/)
- **名稱**：Goodinfo 個股融資維持率與斷頭追繳點位精算終端
- **標的**：任意台股上市櫃個股（如 `2330`、`2317`、`2454`、`2308`、`2382`）
- **核心技術**：透過 Playwright Chrome 引擎繞過 Cloudflare 防護自動爬取 `goodinfo.tw/tw/ShowMarginChart.asp` 信用交易日統計（`#tblDetail`），依台灣證交所 60% 融資成數（初始維持率 `166.67%`）精算四大機構級融資成本線與融資維持率模型：
  1. **WAC 動態存量池法**（每日賣出與現償等比例沖銷，買進按收盤價滾入）
  2. **FIFO 先進先出周轉池法**（由最新日逆向回溯累加融資買進張數至湊滿當日融資餘額）
  3. **20D Rolling 近 20 日短線追高批次成本**
  4. **Anchored AVWAP 區間總買進均價**
- **輸出**：推算個股 **`140%` 警戒價** 與 **`130%` 法定斷頭價**，並產出通過 `node --check` 驗證之深色機構級三窗格互動式 ECharts HTML 看盤報表。

### 7. [`skills/twse-market-margin-wac`](skills/twse-market-margin-wac/)
- **名稱**：TWSE 全上市股票 (`CFICode=ESVUFR`) 與 32 大產業別 WAC 融資維持率全景監測終端
- **標的**：全台灣證券交易所上市普通股（`CFICode = ESVUFR`，共約 1,087 檔、橫跨 32 大產業別）
- **核心技術**：
  1. 自動爬取 `isin.twse.com.tw/isin/C_public.jsp?strMode=2` 篩選 `CFICode = ESVUFR`（有價證券代號及名稱、產業別）。
  2. 批次串接 TWSE 官方全市場信用交易日統計 (`MI_MARGN`) 與每日收盤行情 (`MI_INDEX`)，內建增量日快取引擎（本地 `cache/` 已 gitignore）。
  3. 套用 `goodinfo-margin-maintenance` 之 **WAC 動態存量池演算法（含除權息/拆股/減資自動因子校正）**，精算全市場 1,087 檔個股之 WAC 融資維持率 (%)、140% 警戒價、130% 斷頭價，以及 **32 大上市產業別之加權 WAC 維持率 (%) 與等權平均維持率 (%)**。
- **輸出**：深色機構級互動式 ECharts HTML 全景監測報表（含 32 產業橫向排行、60 日產業 vs 全市場維持率趨勢、產業內個股融資市值 × 維持率散佈圖與全市場即時篩選表）。

### 8. [`skills/moneydj-fund-nav-high-report`](skills/moneydj-fund-nav-high-report/)
- **名稱**：MoneyDJ 基金分類淨值距一年高點比較報表
- **標的**：台灣基金（分類 47，共 377 檔）與各大境內外基金分類（大中華 48、亞洲 8、日本 1、印度 6、中國 51、韓國 31、越南 53 等）
- **核心技術**：
  1. 擷取 MoneyDJ 基金分類 JSON 資料（包含一日、一週、一個月、三個月、今年以來、一年、三年報酬與年化標準差）。
  2. 平行非同步抓取各檔基金詳細頁，擷取最新淨值、一年最高與最低淨值。
  3. 精算「最新淨值距一年最高淨值的差距 %」：`(最新淨值 ÷ 最高淨值(年) − 1) × 100`。
- **輸出**：單檔自含互動式 HTML 報表（散佈圖、篩選器、凍結差距欄位）與 Excel 可直接開之 `funds.csv` 及 `summary.json`。

### 9. [`skills/quant-leveraged-etf-00631l`](skills/quant-leveraged-etf-00631l/)
- **名稱**：台股槓桿 ETF (`00631L` / `00675L`) 隨機微積分波動耗損、雙倍逆價差紅利與夏農惡魔 50:50 再平衡終端
- **標的**：00631L (元大台灣50正2) / 00675L (富邦臺灣加權正2) / 0050 / 台指期
- **核心技術**：連續時間伊藤引理 (Itô's Lemma) 幾何成長率方程式、8% 隱含配息灌入淨值、50:50 再平衡閾值觸發引擎與 DSP/ML 動態曝險濾波。
- **輸出**：深色機構級互動式 ECharts HTML 終端報告。

### 10. [`skills/quant-us-sector-flow-terminal`](skills/quant-us-sector-flow-terminal/)
- **名稱**：美股 40+ 核心標的群 × 11 大 GICS 板塊輪動與「死貓反彈 vs 趨勢反轉」華爾街量化看盤終端
- **標的**：40+ 檔美股核心資產（算力晶片 TSM/NVDA/AMD/AVGO、雲端巨頭 AMZN/MSFT/META、太空車 TSLA/SPCX、資料中心 ORCL/APLD/CRWV、記憶體 MU/STX/WDC、光模組 AAOI/LITE/COHR、ETF 與宏觀避險 XLU/RSP/SGOV/SOXL 等）
- **核心技術**：
  1. **宏觀跨資產避險天平 (Macro Ratio)**：測算避險流入 vs 科技/週期出逃比例，精準判定去槓桿 (De-grossing) 狀態。
  2. **等權 RSP 去中心化 vs SPY 權值失真**：解構 Mag 7 集中度拋售與離散度交易 (Dispersion Trading)。
  3. **死貓反彈微結構診斷**：量縮急縮比率 ($\Delta V\% < -35\%$)、四級訂單拆解 (特大/大單趁彈倒貨) 與散戶參與率 ($RPR > 60\%$)。
  4. **做市商 Delta 動態對沖軋空陷阱 (SOXL vs SOXX)**：解構 3X 槓桿爆買迫使做市商買入 1X 指數對沖之假反彈機制與波動率耗損。
  5. **二次探底 (Secondary Retest) 操盤劇本**：60% 高現金防禦配置與右側反轉驗證條件。
- **輸出**：支援 10 大板塊群組一鍵切換過濾、四級微結構堆疊圖、資金瀑布圖與即時排列表格之深色機構級互動式 ECharts HTML 看盤軟體（通過 `node --check` 驗證）。

### 11. [`skills/quant-statement-analysis`](skills/quant-statement-analysis/)
- **名稱**：台灣股市券商對帳單購買區間個人 vs 全市場價量分布圖 (Volume Profile, VP) 專屬終端
- **標的**：任意台灣證券商成交對帳單 CSV（如 `00400A`、`00685L`、`00631L`、`0052`、`2330` 等個股或 ETF）
- **核心技術**：
  1. **微結構雙向映射 (Dual-Axis VP)**：串接 TWSE MIS 即時 API 與同期全市場日 K 線量價，背景寬柱展示全市場總吞吐量與市場 POC 控制點（萬張），前景亮柱展示個人建倉張數與個人 POC 控制點。
  2. **資產總覽與即時市值 (Total Current Market Value)**：即時連線證交所最新現價，精算總持倉目前市值、損益兩平價、現價與均價差距幅度 (Bias % 乖離率與回本所需漲幅)。
  3. **個人 vs 全市場分箱數據表**：各價階（0.25元分箱）個人建倉張數、金額、全市場成交量、市場佔比與個人市場參與率 (%)。
- **輸出**：深色機構級雙軸沉浸式 ECharts HTML 終端報告（通過 `node --check` 語法驗證）。

### 12. [`skills/quant-dsp-smoothed-heikin-ashi`](skills/quant-dsp-smoothed-heikin-ashi/)
- **名稱**：DSP 級聯平滑平均K線 (Smoothed Heikin-Ashi) 2D 參數網格搜尋與非對稱雙 EMA 機構級量化看盤終端
- **標的**：台股加權指數 (^TWII) / MSCI 台灣期貨主連 (HK.MTWmain) / 0050 / 2330 / 美股 (NVDA, TSM, SPY, QQQ)
- **核心技術**：
  1. **雙階級聯低通濾波 (Cascaded DSP Filter)**：一階 IIR 指數平滑預濾波器 ($N=8$, $\alpha \approx 0.222$, 極點 $z_p = 0.778$, 群延遲 3.5 根 K 棒) 級聯 Heikin-Ashi 質心自回歸濾波器（第二極點 $z_2 = 0.5$），阻帶滾降斜率達 -40 dB/dec，衰減高頻微結構噪音超過 90%，濾除 61% 假突破雜訊。
  2. **非對稱雙 EMA 網格優化 (Asymmetric Dual-EMA Grid Search, `--ema-exit`)**：突破單一 EMA 8 產生 75%「低賣高買」洗盤磨耗的物理極限，引入快進場（$N_{entry}=12$，捕捉起漲點）與慢出場（$N_{exit}=27 \sim 30$，提供強大趨勢持續慣性）非對稱架構，大幅降低交易次數 49%，獲利因子飆升至 6.20。
  3. **四態動量差值振盪器 ($\Delta SHA_t = SHA\_Close_t - SHA\_Open_t$)**：四色動量柱（亮紅加速多、暗紅滯漲多、亮綠加速空、暗綠力竭空）結合「強多無下影」、「強空無上影」與「十字星變盤」微結構形態識別。
  4. **嚴格零未來函數執行協議**：$t$ 日收盤定格確認信號，嚴格於 $t+1$ 日開盤價 (Next-Day Open) 市價敲進/平倉。
  5. **跨市場實證數據 (2020~2026)**：
     - **HK.MTWmain 🥇 總報酬冠軍 (Entry 12 / Exit 27)**：總報酬 **+334.08%** (大盤 B&H +289.87%，**Alpha +44.21%**)、CAGR **25.81%**、MDD **-18.45%** (大盤 -35.51%，回撤砍半)、夏普 **1.36**、卡瑪 **1.40**、獲利因子 **6.20**、交易次數從 77 筆腰斬至 **39 筆** (年均僅 6.1 筆)。
     - **HK.MTWmain 🛡️ 極致防禦首選 (Entry 12 / Exit 30)**：總報酬 **+299.17%**、MDD 僅 **-13.79%** (大盤 -35.51%，**回撤壓縮 61%**)、卡瑪比率 **1.75** (全網格第一)、勝率 **57.89%**、獲利因子 **5.98**、38 筆交易。
     - **^TWII (加權指數對稱基準)**：總報酬 **+215.86%** (Alpha +87.58%)、CAGR **18.13%**、MDD **-12.52%** (大盤 -31.63%)、夏普 **1.38**、卡瑪 **1.45**、獲利因子 **2.91**。
  6. **多元資料來源支援**：支援 `moomoo OpenD (127.0.0.1:11111)` 期貨與美港股直連，以及 `yfinance` 全球指數與個股自動暖機抓取。
- **輸出**：內嵌「🏆 參數網格搜尋優化矩陣卡片」、圖層開關按鈕群（個別隱藏/顯示平滑K線、買賣點標記、原始K線、收盤折線、進場EMA、出場EMA、MA20/60）、**✨ 一鍵極簡純淨模式**、**🔍 專注主圖模式 (84%全屏大圖)**、HUD 即時遙測數據列、經典市場狀態一鍵直達、逐筆對帳單 Click-to-Zoom 聯動聚焦之深色機構級 4 窗格 ECharts HTML 看盤軟體（通過 `node --check` 語法驗證）。

### 13. [`skills/quant-channel-baseline-terminal`](skills/quant-channel-baseline-terminal/)
- **名稱**：通道中線模型演算法 × Squeeze Momentum Deluxe 專業看盤終端 (時空雙重引力融合與多空分界線系統)
- **標的**：台股加權指數 (^TWII) / 美股科技 (SPY, QQQ, NVDA, TSM) / 個股 / 槓桿 ETF (00631L, 00685L)
- **核心技術**：
  1. **通道中線 (`mid_baseline`) 演算法**：提取自 `Squeeze Momentum Deluxe` (EliCobra 經典模型)，結合唐奇安空間幾何極值中心 ($z\_hl2 = (\max_{len} + \min_{len})/2$) 與時域移動平均質心 ($av = \text{SMA}(hl2, len)$) 雙引力場中和，消除單日長影線階梯狀假信號，比純均線靈敏 50%。
  2. **非對稱雙通道中線與 2D 參數網格搜尋優化 (`--len-exit`)**：支援進場採用敏銳長度捕捉轉折（如 $len_{entry}=20$），出場採用平滑長度抱大浪（如 $len_{exit}=32$），有效對沖主升段中途洗盤甩轎。
  3. **五大核心多空分界線架構**：
     - **模式 1 (核心預設)**：通道中線基準穿透 ($Close > mid\_in$ 買進、$Close < mid\_out$ 賣出避險)。
     - **模式 2**：通道中線 + 0.2 ATR 空間裕度（過濾假突破）。
     - **模式 3**：雙向 ATR 滯後帶（施密特觸發器，降低橫盤磨損）。
     - **模式 4**：通道中線 + Squeeze 動量加速度共振 ($Close > mid \land Mom > 0$)。
     - **模式 5**：Squeeze Deluxe 二階 Signal 訊號線 ($Signal > 0$)。
  4. **全域參數網格最佳化成果實證 (^TWII 2020-01-01 ~ 2026-11-27)**：
     - 👑 **非對稱總報酬冠軍 (Entry 20 / Exit 32, m1)**：累積總報酬 **+283.05%** (大盤 +225.55%，超額 Alpha **+57.50%**)，CAGR **21.49%**，MDD **-14.75%** (回撤減半)，夏普比率 **1.50**，獲利因子 **4.01**。
     - 🛡️ **非對稱防禦卡瑪冠軍 (Entry 28 / Exit 21, m1)**：累積總報酬 **+269.91%**，MDD 僅 **-12.49%** (回撤壓縮 60.5%)，卡瑪比率 **1.67** (大盤 2.83 倍)。
     - 🏆 **對稱中線最佳長度 (len 37, m1)**：累積總報酬 **+244.20%**，MDD **-14.20%**，獲利因子 **5.01**，交易次數精簡至 **55 筆**。
     - 🎯 **模式 5 超高勝率之王 (len 33, sig 3, m5)**：勝率 **71.43%**，獲利因子 **7.68**，累積總報酬 **+252.19%** (年化僅約 3 筆，機構低頻首選)。
     - ⚖️ **模式 1 經典基準中線 (len 20, m1)**：累積總報酬 **+241.28%**，MDD **-15.85%**。
  5. **動態多空視覺規範**：收盤價採用灰色透明折線 (`rgba(148, 163, 184, 0.45)`)，股價散點依當前模型多空相態動態著色（站穩中線紅色多頭、跌破中線綠色空頭），疊加霓虹天藍進場中線與可選紫色虛線出場中線。
  6. **純前端 2ms 即時 DSP 重算引擎**：頂部內建六大網格預設按鈕，可自由拖曳調整 len/len_exit/sig/dfl/trs 五大參數，全歷史 K 線各項指標、紅綠散點、KPI 與逐筆對帳單毫秒連動刷新。
- **輸出**：深色機構級互動式 ECharts HTML 看盤終端（通過 `node --check` 語法驗證）。

---
*Created by [delezue](https://github.com/delezue)*
