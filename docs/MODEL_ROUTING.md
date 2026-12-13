# MODEL_ROUTING.md — 執行引擎切換與防呆路由

本文件定義「誰做哪一步」。數據鐵律與 Schema 見 `SYSTEM_SPEC.md`；本檔只管模型／Agent／本地腳本的分工與切換。

## 0. 一句話鐵律

> 日常＝平衡型主力＋模板＋audit；旗艦＝僅觸發日／週覆盤做推演與反方審計；任何加減乘除與缺漏清查一律腳本，模型不得心算或填補。

## 1. 任務分工表

| 執行角色 | 最適合的步驟 | 為什麼 | 使用邊界 |
| --- | --- | --- | --- |
| **本地程式腳本**（`scripts/audit_market_history.py`、`scripts/check_deep_triggers.py` 等） | null／Schema 檢核；區間高低點與漲跌幅；融資累計增減；T1–T7 觸發檢查；合併寫回 JSON | 確定性邏輯，零幻覺、可重現、不耗 LLM 額度 | 每次更新 `market_history.json` 後**必跑** audit；再跑觸發檢查；摘要再餵給模型 |
| **日常主力模型**（平衡型，如 Gemini 4 Hydrogen 同級） | 盤前 08:30／盤後 20:00 標準報告；依已查證數據產出單日 JSON；載入規格接續日常追蹤 | 重穩定遵循規範、不改 Schema、缺值填 `null` | **預設引擎**；乾淨上下文（`SYSTEM_SPEC` + 最新 history／audit） |
| **深度推理模型**（旗艦／高推理） | 重大轉折連鎖推演；檢視規格盲點與邊界衝突；跨日覆盤與反方審計 | 多維指標矛盾時需深邏輯鏈 | **禁止日常預設**；僅觸發條件或週五校準 |
| **Coding Agent**（Cursor／Claude Code 等） | 改規格／腳本／JSON；批次補缺漏；排程與報表；跑終端機驗證 | 多檔案同步＋可直接執行 audit | 只改指定範圍；改完立刻跑 audit |
| **輕量／臨時對話** | 壓縮新聞／長文；零歷史 Prompt 回歸測試 | 不污染主線上下文 | 結論帶回主線；測試必開新對話 |

## 2. 禁止旗艦日常化

### 2.1 預設鎖死

- 盤前／盤後標準循環：**只用日常主力模型**。
- 旗艦對話單獨開、用完即停；不得用旗艦重寫日常填表報告。
- 報告開頭必填：`深度推理：否` 或 `深度推理：是（觸發：…）`。

### 2.2 升級觸發條件（命中任一 → 才可開旗艦）

| ID | 條件 |
| --- | --- |
| T1 | `us10y_yield_pct >= 4.80` 或單日變動 `abs(us10y_daily_change_bps) >= 10` |
| T2 | `usd_twd_close >= 33.00` 或單日變動 `abs(usd_twd_change_cents) >= 10`（≥1 角） |
| T3 | 外資台指期淨空 `foreign_tx_net_oi_contracts <= -85000` |
| T4 | 外資現貨連賣 `foreign_spot_streak_days <= -5` |
| T5 | 兩市跌停 `total_limit_down_stocks >= 100` |
| T6 | 融資單日變化 `margin_daily_change_twd_100m <= -50` |
| T7 | 指數單日跌幅 `taiex_change_pct <= -3` 或收盤／低點跌破前次紀錄低點 |

未命中任何 Tx → **不准**切換旗艦。週五可做一次「未觸發也允許」的週度覆盤（仍建議先跑 audit）。

**機器檢查（唯一權威判定）：**

```text
py -3 scripts/check_deep_triggers.py
py -3 scripts/check_deep_triggers.py --json
py -3 scripts/check_deep_triggers.py --date YYYY-MM-DD --session POST_MARKET
```

結束碼：`1`＝建議深度推理；`0`＝不建議；`2`＝錯誤。報告標頭的「深度推理：…」應直接引用腳本輸出的 `deep_reasoning_label`，禁止模型自行勾選。

### 2.3 旗艦產出範圍（只做這些）

- 連鎖推演、矛盾檢核、風險燈號覆核、四大賣壓竭盡指標是否鬆動。
- **不做**：日常模板逐欄填空重跑、自行重算 audit 已給的數字。

## 3. 禁止模型兼做算數

### 3.1 算數黑名單（模型不得心算／重算／估算）

- 區間收盤漲跌點／％
- 融資餘額區間差與加總、單日融資加總
- null 缺漏計數與核心缺漏清單
- 連買／連賣天數（若已由腳本或歷史欄位給定，只引用）
- 任何「約等於」「我估算」的衍生數值

### 3.2 強制順序

```text
蒐集可查證數據 → 寫入／更新 JSON → 跑 audit → 將 audit 摘要貼入提示詞 → 模型只解讀
```

### 3.3 報告分欄（防呆）

| 區塊標籤 | 內容來源 | 模型可否改寫數字 |
| --- | --- | --- |
| `[AUDIT]` | 腳本 stdout／存檔摘要 | 否；整段引用 |
| `[INTERPRETATION]` | 結構含義、燈號、觸發是否滿足、明日觀察點 | 是（論述）；引用數字須與 AUDIT／JSON 原文一致 |
| `[JSON]` | 單日標準物件 | 可組裝欄位，但數值須來自已查證來源；缺漏=`null` |

## 4. 一週切換節奏

1. **每日盤前／盤後**：日常主力 → 報告＋JSON → Coding Agent／腳本寫入 → audit → 歸檔。
2. **觸發日或每週五**：audit 摘要＋本週 records → 旗艦結構／硬指標檢查 → **另開對話**反方審計（只帶規格＋資料＋audit，要求挑錯）。
3. **改規則／改腳本**：Coding Agent 實作 → audit → 臨時對話做零歷史 Prompt 測試。

## 5. 交接產物（每輪固定）

| 產物 | 路徑慣例 | 產生者 |
| --- | --- | --- |
| Audit 摘要 | 終端機輸出；可選 `reports/YYYY-MM-DD_{SESSION}.audit.txt` | 本地腳本 |
| 結構報告 | `reports/YYYY-MM-DD_{SESSION}.md` | 日常主力（觸發日可附旗艦附錄） |
| 單日 JSON | 寫入 `data/market_history.json`；範例見 `reports/samples/` | 日常主力組裝、Agent 寫檔 |

## 6. 啟動口令（貼給 Agent）

**日常：**

> 請閱讀 `SYSTEM_SPEC.md` 與 `docs/MODEL_ROUTING.md`。先執行 `py -3 scripts/audit_market_history.py`，再依時段產出報告與 JSON。禁止心算；`[AUDIT]` 區塊只引用腳本輸出。未命中觸發條件不得啟用深度推理。

**觸發日／週覆盤：**

> 深度推理任務：僅根據 `SYSTEM_SPEC.md`、本週 `market_history.json` records 與 audit 摘要，做結構推演與反方挑錯。不要重算已給定數字；不要重寫日常填表。

## 7. 相關文件

- 數據與 SOP：`SYSTEM_SPEC.md`
- 每日待辦（自動化用）：`docs/DAILY_CHECKLIST.md`
