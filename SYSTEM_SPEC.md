# SYSTEM_SPEC.md — 台股市場多空結構與資金風險預警系統

## 1. 系統定位與核心心法

本系統為量化風控與市場微結構分析規格，旨在追蹤總經利率錨點、匯率資金流向、機構籌碼博弈與市場信用槓桿，過濾單日消息雜訊，識別系統性去槓桿與結構性反轉訊號。

## 2. 數據防呆與反幻覺鐵律（CRITICAL）

1. **狀態標記強制揭露**：每筆分析必須標註 `date` 與 `session`（`PRE_MARKET` 08:30 CST / `POST_MARKET` 20:00 CST）。若遇休市、週末或盤前尚未開盤，嚴禁將未開盤當日標記為已收盤，必須沿用最近一個已結算交易日數據並註明基準日。
2. **紀錄級 `data_quality`（寫入 JSON 必填）**：
   - `VERIFIED`：當日核心欄位均可查證且已填齊。
   - `PARTIAL_VERIFIED`：部分欄位可查證、其餘缺漏填 `null`（歷史錨點日常見）。
   - `PENDING`：當日尚未結算或關鍵數據未公布，多數欄位可為 `null`。
3. **欄位級來源可信度（報告內文揭露）**：
   - `[SUCCESS]`：官方或即時可查證之最新數據。
   - `[FALLBACK]`：盤前或跨時區尚未更新，沿用前一交易日結算值。
   - `[PENDING/STALE]`：數據缺漏或尚未公布；JSON 中一律填 `null`，嚴禁以 `0` 或推測值替代。
4. **美股採樣抗雜訊規則**：僅採信美股正規盤（09:30–16:00 ET）正式收盤價與成交量，不採信美東夜盤（23/5 制度下台灣白天時段）之薄量波動作為趨勢定調。

## 3. 資料檔與 Schema（v1.0.0）

- 歷史庫：`data/market_history.json`
- 報告模板：`reports/_template_trend_log.md`
- 單日寫入範例：`reports/samples/YYYY-MM-DD_{SESSION}.json`
- 每日報告歸檔：`reports/YYYY-MM-DD_{SESSION}.md`

頂層結構：

```json
{
  "schema_version": "1.0.0",
  "timezone": "Asia/Taipei",
  "records": [ /* Record */ ]
}
```

單筆 `Record` 欄位：

| 區塊 | 欄位 |
|------|------|
| meta | `date`, `session`, `is_settlement_day`, `data_quality` |
| `rates` | `us10y_yield_pct`, `us10y_daily_change_bps` |
| `fx` | `usd_twd_close`, `usd_twd_change_cents` |
| `institutional_flows` | `foreign_spot_net_twd_100m`, `foreign_spot_streak_days`, `foreign_tx_net_oi_contracts`, `foreign_tx_oi_daily_change`, `futures_spot_basis_pts` |
| `credit_and_breadth` | `margin_balance_twd_100m`, `margin_daily_change_twd_100m`, `margin_weekly_change_twd_100m`, `total_limit_down_stocks`, `taiex_turnover_twd_100m` |
| `key_levels` | `taiex_close`, `taiex_change_pts`, `taiex_change_pct`, `taiex_high`, `taiex_low`, `tsmc_2330_close`, `tsmc_2330_change_twd` |
| `notes` | `daily_structure_summary`, `next_day_trigger_playbook` |

單位約定：金額類 `*_twd_100m` 為「億元」；`foreign_tx_*` 為口數；基差為點。

## 4. 核心監控指標與警戒紅線

- **利率／匯率**：`us10y_yield_pct` 紅線 `4.80%`；`usd_twd_close` 紅線 `33.00`。
- **機構／衍生品**：`foreign_tx_net_oi_contracts` 淨空警戒 `|淨部位| >= 85,000`（即淨空逾 85,000 口）；關注 `foreign_spot_net_twd_100m` 與 `futures_spot_basis_pts`。
- **信用／廣度**：`margin_*`、`total_limit_down_stocks`、`taiex_turnover_twd_100m`。
- **價格防線**：`taiex_close` / `taiex_low`；`tsmc_2330_close`（如 2,000 元整數關卡）。

## 5. 五級風險燈號與外資賣壓竭盡判定

- **風險燈號**：`[低風險]` / `[中度風險]` / `[中高風險]` / `[高風險]` / `[極高風險]`。
  - 觸發 `[極高風險]`（多條件共振時優先標示）：`US10Y >= 4.80%`、`USD/TWD >= 33.00`、外資台指期淨空單逾 85,000 口且現貨連續大賣、融資單日大減或兩市跌停逾百家。
- **外資賣壓竭盡（結構反轉）四大硬指標**（須同時滿足或連續收斂才可解除高風險警報）：
  1. `US10Y` 回落並站穩 4.80% 以下。
  2. `USD/TWD` 止貶回升至 33.00 元以內。
  3. 外資台指期淨空單縮減至 85,000 口以內。
  4. 外資現貨轉為連續 3 個交易日買超。

## 6. Agent 標準作業程序（SOP）

1. 閱讀本規格書與 `docs/MODEL_ROUTING.md`（執行引擎切換；禁止旗艦日常化與模型心算）。
2. 讀取 `data/market_history.json` 取得歷史時間序列與最近一筆基準紀錄。
3. 執行 `py -3 scripts/audit_market_history.py`（或 `python`）檢核缺漏欄位與區間累計變化；報告中 `[AUDIT]` 區塊只引用腳本輸出。
4. 依執行時段（`PRE_MARKET` / `POST_MARKET`）蒐集最新可查證公開數據；缺漏填 `null`。
5. 套用 `reports/_template_trend_log.md` 產出結構分析報告（簡潔、無情緒渲染），標註風險燈號與「深度推理：否｜是（觸發：…）」，歸檔至 `reports/YYYY-MM-DD_{SESSION}.md`。
6. 報告末尾附上完整單筆標準 JSON（含 `data_quality`），append 寫回 `data/market_history.json` 的 `records`（同日同時段則覆寫，勿重複插入）。
7. 每日／每週勾選清單與自動化 Job 定義見 `docs/DAILY_CHECKLIST.md`。

## 7. 目錄結構

```text
twse-macro-flow-sentinel/
├── SYSTEM_SPEC.md
├── README.md
├── docs/
│   ├── MODEL_ROUTING.md      # 模型／Agent／腳本路由
│   └── DAILY_CHECKLIST.md    # 每日待辦與自動化 Job
├── data/
│   └── market_history.json
├── scripts/
│   ├── audit_market_history.py
│   └── check_deep_triggers.py   # T1–T7 深度推理觸發檢查
└── reports/
    ├── _template_trend_log.md
    ├── samples/
    └── YYYY-MM-DD_{SESSION}.md
```
