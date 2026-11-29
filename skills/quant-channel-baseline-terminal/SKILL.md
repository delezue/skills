---
name: quant-channel-baseline-terminal
description: 站在華爾街機構量化基金經理人與數位訊號處理 (DSP) 專家視角，深度實現提取自 Squeeze Momentum Deluxe (EliCobra 經典模型) 之唐奇安空間幾何極值與移動平均時間質心融合「通道中線 (mid_baseline) 模型演算法」與多空分界線系統。支援以灰色透明收盤價折線疊加依多空相態動態著色之紅綠股價散點（站穩中線 Close >= mid 紅色多頭、跌破中線 Close < mid 綠色空頭），內建 2ms 純前端即時 DSP 重算引擎，提供五大多空分界線架構（通道中線基準穿透、ATR 裕度、雙向滯後帶、動量共振、Signal 線）、外通道帶切換與副圖雙模式（Directional Flux vs 中線乖離率 Bias %），即時連動刷新累積報酬、年化 CAGR、最大回撤 MDD、夏普比率、卡瑪比率與逐筆對帳單。當使用者提及「通道中線」、「通道中線模型演算法」、「站穩通道中線」、「跌破通道中線」、「Squeeze Deluxe 看盤終端」、「灰色透明折線紅綠散點」或要求分析任意台股/美股標的之通道中線量化回測與 HTML 看盤工具時自動觸發。
---

# 通道中線模型演算法 × Squeeze Momentum Deluxe 專業看盤終端

## 1. 技能概述 (Overview)

本技能站在 **華爾街機構量化基金經理人 (Institutional Portfolio Manager)** 與 **數位訊號處理 (Quant ML & DSP Researcher)** 專家的雙重視角，完整實現了提取自 `Squeeze Momentum Deluxe` (EliCobra 經典模型) 基於唐奇安通道空間邊界與時間序列移動平均質心融合之 **「通道中線 (Channel Baseline / `mid_baseline`) 模型演算法」** 與 **多空分界線交易系統**。

本技能核心交付物為一套具備 **純前端 2ms 即時重算引擎** 的深色機構級互動式 HTML 看盤終端。使用者可在圖表上方直接切換 **五大核心多空分界線架構**，拖曳滑桿調整 **`len` (動量長度與通道窗口)**、**`sig` (平滑期數)**、**`dfl` (方向通量)** 與 **`trs` (背離靈敏度)**，全歷史 1,800+ 根 K 線的各項指標微結構、紅綠多空散點、策略績效 KPI 與逐筆對帳單將在毫秒內同步重新計算並無縫刷新！

---

## 2. 通道中線與 Squeeze Deluxe 核心模型演算法

### 2.1 通道中線 (`mid_baseline`) 數學演算法
通道中線不是傳統單純的均線，而是「幾何極值空間中心」與「統計時間質心」的雙引力場中和架構：

1. **每日中位數質心**：$hl2_t = \frac{High_t + Low_t}{2}$
2. **時域低通濾波均線**：$av_t = \text{SMA}(hl2, len)$
3. **空間邊界極值對稱軸**：$z\_hl2_t = \frac{\max_{i \in [0, len-1]}(High_{t-i}) + \min_{i \in [0, len-1]}(Low_{t-i})}{2}$
4. **雙軌融合通道中線**：
   $$mid\_baseline_t = \frac{z\_hl2_t + av_t}{2} = \frac{\frac{High_{max} + Low_{min}}{2} + \text{SMA}(hl2, len)}{2}$$

* **抗噪優勢**：若單用唐奇安中線，單日長影線會霸佔極值整整 $len$ 天造成階梯狀失真；融入 SMA 均線後，單日毛刺影響被稀釋 50%，兼具突發突破時比純均線快 50% 的動態跟進優勢。

### 2.2 Squeeze Momentum 一階動量導數
1. **空間寬度正規化**：$z\_width_t = High_{max} - Low_{min}$
2. **無量綱離差振盪器**：$raw\_osc_t = \frac{Close_t - mid\_baseline_t}{z\_width_t} \times 100$
3. **最小二乘法線性回歸瞬時速度**：
   $$Mom_t = \text{linreg}(raw\_osc, len, 0) = \overline{raw\_osc} + Slope \times \frac{len - 1}{2}$$
4. **二階平滑訊號線**：$Signal_t = \text{SMA}(Mom, sig)$

### 2.3 波動率擠壓狀態 (Squeeze Classification)
比較收盤價標準差與真實波動區間 ATR：
* 🔴 **極度擠壓 (High Squeeze, 紅點)**：$stdev(Close, len) < 0.50 \times ATR(len)$
* 🟠 **中度擠壓 (Mid Squeeze, 橘點)**：$stdev(Close, len) < 0.75 \times ATR(len)$
* 🟡 **輕度擠壓 (Low Squeeze, 黃點)**：$stdev(Close, len) < 1.00 \times ATR(len)$
* 🔘 **無擠壓 / 擴張釋放 (No Squeeze, 灰點)**：$stdev(Close, len) \ge 1.00 \times ATR(len)$

### 2.4 中線乖離率指標 (Bias % Telemetry)
$$\text{Bias}\%_t = \frac{Close_t - mid\_baseline_t}{mid\_baseline_t} \times 100\%$$
* 衡量價格脫離時空平衡中樞之動態彈簧拉力，$\text{Bias}\% < -10\%$ 往往對應深層均值回歸強反彈窗口。

---

## 3. 五大核心多空分界線架構 (Multi-Model Regime Architectures)

終端頂部支援即時切換五大多空模型：

| 模型架構 | 買入進場條件 (多頭站穩) | 賣出避險條件 (空頭跌破) | 特徵與適用場景 |
| :--- | :--- | :--- | :--- |
| **模式 1 (核心預設)<br>通道中線基準穿透** | $Close_{t-1} > mid\_baseline_{t-1}$ | $Close_{t-1} < mid\_baseline_{t-1}$ | **總報酬最高 (+241.3%)**，MDD -15.8% (腰斬)，最敏銳純粹的引力多空分界線。 |
| **模式 2<br>空間 ATR 裕度站穩** | $Close_{t-1} > mid + 0.2 \times ATR$ | $Close_{t-1} < mid$ | 增加 0.2 ATR 緩衝濾波，過濾假突破，回撤維持 -15.9%。 |
| **模式 3<br>雙向 ATR 滯後帶** | $Close_{t-1} > mid + 0.2 \times ATR$ | $Close_{t-1} < mid - 0.2 \times ATR$ | 施密特滯後觸發器 (Schmitt Trigger)，有效降低橫盤震盪磨損。 |
| **模式 4<br>中線 + 動量共振** | $Close > mid \land Mom > 0$ | $Close < mid$ | 價位與速度向量同時爆發，在 Squeeze 動量柱為正時確認買進。 |
| **模式 5<br>Squeeze Deluxe Signal**| $Signal_{t-1} > 0$ | $Signal_{t-1} < 0$ | 原版 EliCobra 二階平滑動量線，交易筆數最少 (34筆)。 |

---

## 4. 檔案架構與 CLI 生成腳本

* **核心生成腳本**：[`scripts/generate_channel_baseline_terminal.py`](file:///C:/Users/Anu/.gemini/config/skills/quant-channel-baseline-terminal/scripts/generate_channel_baseline_terminal.py)

### CLI 指令用法：
```bash
python "C:\Users\Anu\.gemini\config\skills\quant-channel-baseline-terminal\scripts\generate_channel_baseline_terminal.py" \
  --symbol ^TWII \
  --start 2020-01-01 \
  --len 20 \
  --len-exit 32 \
  --sig 3 \
  --dfl 28 \
  --trs 30 \
  --model m1
```

### CLI 參數一覽表：
| 參數 | 預設值 | 說明 |
| :--- | :---: | :--- |
| `--symbol` | `^TWII` | 標的代碼（支援 `^TWII`、`2330.TW`、`00631L.TW`、`SPY`、`QQQ`、`NVDA`、`TSM` 等） |
| `--start` | `2020-01-01` | 回測評估起始日（自動向前預抓 220 天作為指標暖機，確保起始日均線不缺失） |
| `--end` | 今日日期 | 回測評估結束日 |
| `--len` | `20` | 動量長度與通道進場窗口（可設 7 ~ 50，預設 20 為金融標準月） |
| `--len-exit`| None | 通道出場取樣窗口（可設 7 ~ 50，非對稱模式下出場獨立平滑，預設與 `--len` 相同） |
| `--sig` | `3` | Signal 訊號線平滑期數（可設 1 ~ 10） |
| `--dfl` | `28` | Directional Flux 方向通量平滑期數（可設 7 ~ 50） |
| `--trs` | `30` | 背離靈敏度閾值（可設 20 ~ 40） |
| `--model` | `m1` | 初始預設多空分界線架構（`m1`, `m2`, `m3`, `m4`, `m5`） |
| `--out` | 自動命名 | 自定義 HTML 儲存路徑（預設同步儲存於 `D:\Python\_tmp\` 與當前目錄） |

---

## 5. 看盤終端視覺規範與互動功能

1. **股價呈現規格**：
   * **收盤價採用灰色透明折線** (`rgba(148, 163, 184, 0.45)`)，線條輕盈純淨。
   * **股價散點依當前模型多空相態動態著色**：
     * 站穩中線 / 多頭相態：**亮紅色散點** (`#ef4444`)。
     * 跌破中線 / 空頭相態：**亮綠色散點** (`#10b981`)。
2. **多窗格同步十字準線 (`axisPointer.link`)**：
   * **Pane 1 (主圖)**：收盤價折線 + 紅綠散點 + 買賣三角形標籤 + 霓虹藍通道進場中線 + (非對稱時可選紫色虛線出場中線) + (可選外通道帶 & K線蠟燭圖)。
   * **Pane 2 (動量)**：4 態色彩動量柱 ($Mom$) + Signal 金黃線 + 零軸擠壓圓點 + $\pm trs$ 虛線門檻。
   * **Pane 3 (通量或乖離)**：支援一鍵切換 **Directional Flux 漸層面積圖** 或 **中線乖離率 (Bias %) 雙色柱狀圖**。
   * **Pane 4 (部位)**：策略多單持倉狀態長條帶 (100% 滿倉亮紅 / 0% 空手深灰)。
3. **頂部 HUD 即時遙測數據列**：滑鼠滑動時即時輸出日期、收盤價、漲跌幅、**通道中線數值**、**距中線點數與乖離率**、多空狀態、Mom 振盪值、Squeeze 狀態與持倉部位。
4. **一鍵六大預設按鈕 (包含全域網格最佳化成果)**：
   * 👑 **非對稱總報酬王**：`len=20, len_exit=32, m1`（總報酬 **+283.05%**，MDD **-14.75%**，PF **4.01**，Alpha **+57.50%**）
   * 🛡️ **非對稱卡瑪冠軍**：`len=28, len_exit=21, m1`（總報酬 **+269.91%**，MDD **-12.49%**，Calmar **1.67**）
   * 🏆 **網格對稱最佳長度**：`len=37, m1`（總報酬 **+244.20%**，MDD **-14.20%**，PF **5.01**）
   * 🎯 **模式5 高勝率波段**：`len=33, sig=3, m5`（勝率 **71.43%**，獲利因子 **7.68**，總報酬 **+252.19%**）
   * ⚡ **模式5 敏銳動量突破**：`len=14, sig=7, m5`（總報酬 **+259.19%**，勝率 **52.38%**）
   * ⚖️ **模式1 經典基準中線**：`len=20, m1`（總報酬 **+241.28%**，MDD **-15.85%**）
5. **逐筆交易對帳單穿透**：點擊下方表格任一筆交易紀錄，圖表自動聚焦平移至該次交易走勢。

---

## 6. 品質護欄與驗證機制 (QA)

* 所有產出的 HTML 看盤工具必須通過 `node --check` 語法測試（Exit Code 0）。
* 遵循台股紅漲綠跌鐵律（紅色上漲/多頭、綠色下跌/空頭）。
* 雙路徑同步儲存機制（`D:\Python\_tmp\` 與工作區）。
