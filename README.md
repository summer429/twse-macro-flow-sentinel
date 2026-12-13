專案套件：**獨立交接規格書（`SYSTEM_SPEC.md`）**，以及**Python 自動檢核與計算腳本（`audit_market_history.py`）**


---

### 一、 Git Repository 專案名稱與目錄結構建議

**推薦專案名稱：** `twse-macro-flow-sentinel`（台股總經資金流與風險哨兵）

* **備選短名稱：** `tw-market-risk-radar` 或 `taiex-liquidity-monitor`
* **建議目錄結構：**
```text
twse-macro-flow-sentinel/
├── SYSTEM_SPEC.md              # Agent 執行與交接規格書（規則與防呆鐵律）
├── data/
│   └── market_history.json     # 跨日累積的結構化市場時間序列資料庫
├── scripts/
│   └── audit_market_history.py # 缺漏欄位檢核與累計跌幅／融資統計腳本
└── reports/                    # 每日盤前（08:30）與盤後（20:00）產出歸檔

```



---

### 二、 獨立交接規格書：`SYSTEM_SPEC.md`

你可以直接複製以下內容存為 `SYSTEM_SPEC.md`，作為任何外部 Agent（Cursor、Claude Code、Cloud Agent 或網頁端 LLM）接手分析時的最高指導文件：

```markdown
# SYSTEM_SPEC.md — 台股市場多空結構與資金風險預警系統

## 1. 系統定位與核心心法
本系統為量化風控與市場微結構分析規格，旨在追蹤總經利率錨點、匯率資金流向、機構籌碼博弈與市場信用槓桿，過濾單日消息雜訊，識別系統性去槓桿與結構性反轉訊號。

## 2. 數據防呆與反幻覺鐵律（CRITICAL）
1. **狀態標記強制揭露**：每筆分析必須標註 `統計日期` 與 `執行時段`（`PRE_MARKET` 08:30 CST / `POST_MARKET` 20:00 CST）。若遇休市、週末或盤前尚未開盤，嚴禁將未開盤當日標記為已收盤，必須沿用最近一個已結算交易日數據並註明基準日。
2. **來源可信度標籤**：
   - `[SUCCESS]`：官方或即時可查證之最新數據。
   - `[FALLBACK]`：盤前或跨時區尚未更新，沿用前一交易日結算值。
   - `[PENDING/STALE]`：數據缺漏或尚未公布，JSON 中一律填 `null`，嚴禁以 `0` 或推測值替代。
3. **美股採樣抗雜訊規則**：僅採信美股正規盤（09:30–16:00 ET）正式收盤價與成交量，不採信美東夜盤（23/5 制度下台灣白天時段）之薄量波動作為趨勢定調。

## 3. 核心監控指標（4 維度 11 欄位）
所有數據須同步更新至 `data/market_history.json`：
- **利率與匯率錨點**：`us10y_yield_pct`（警戒紅線 `4.80%`）、`usd_twd_close`（警戒紅線 `33.00` 元）。
- **機構現貨與衍生品**：`foreign_spot_net_twd_100m`（外資現貨買賣超）、`foreign_tx_net_oi_contracts`（外資台指期淨部位，警戒線 `-85,000` 口）、`futures_spot_basis_pts`（期現貨正逆價差）。
- **信用槓桿與市場廣度**：`margin_balance_twd_100m`（集中市場融資餘額）、`margin_daily_change_twd_100m`、`total_limit_down_stocks`（兩市跌停家數）、`taiex_turnover_twd_100m`。
- **關鍵價格防線**：`taiex_close` / `taiex_low`、權值核心 `tsmc_2330_close`（如 `2,000` 元整數關卡）。

## 4. 五級風險燈號與外資賣壓竭盡判定
- **風險燈號分級**：`[低風險]` / `[中度風險]` / `[中高風險]` / `[高風險]` / `[極高風險]`。
  - 觸發 `[極高風險]` 條件：`US10Y >= 4.80%`、`USD/TWD >= 33.00`、外資台指期淨空單逾 `85,000` 口且現貨連續大賣、融資單日大減或兩市跌停逾百家。
- **外資賣壓竭盡（結構反轉）四大硬指標**（須同時滿足或連續收斂才可解除高風險警報）：
  1. `US10Y` 回落並站穩 **4.80%** 以下。
  2. `USD/TWD` 止貶回升至 **33.00** 元以內。
  3. 外資台指期淨空單（`TX Net OI`）縮減至 **85,000 口** 以內。
  4. 外資現貨轉為 **連續 3 個交易日買超**。

## 5. Agent 標準作業程序（SOP）
1. 讀取 `data/market_history.json` 取得歷史時間序列與最近一筆基準紀錄。
2. 執行 `python scripts/audit_market_history.py` 檢核缺漏欄位與區間累計變化。
3. 蒐集最新交易日公開數據，產出簡潔、無情緒渲染之結構分析報告，並於報告末尾輸出最新一筆標準 JSON 物件供寫回 `market_history.json`。

```

---

### 三、 自動檢核與區間計算腳本：`scripts/audit_market_history.py`

這段 Python 腳本不需要安裝任何第三方套件（僅使用標準函式庫 `json`、`pathlib`），可直接執行來**掃描所有 `null` 缺漏欄位**，並自動計算**區間指數高低點跌幅**與**融資餘額累計增減**：

```python
import json
from pathlib import Path

DATA_PATH = Path("data/market_history.json")


def audit_and_summarize(file_path: Path = DATA_PATH) -> None:
    if not file_path.exists():
        print(f"[ERROR] 找不到檔案: {file_path}")
        return

    with file_path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    records = payload.get("records", [])
    if not records:
        print("[WARN] records 陣列為空。")
        return

    # 依日期由舊到新排序
    records.sort(key=lambda r: r.get("date", ""))

    print("=" * 60)
    print(f"📊 市場歷史資料庫檢核報告（共 {len(records)} 筆紀錄）")
    print("=" * 60)

    # 1. 掃描每筆紀錄的 null 缺漏欄位
    print("\n🔍 [1] 缺漏欄位（null）清查：")
    for rec in records:
        date_str = rec.get("date", "UNKNOWN")
        quality = rec.get("data_quality", "UNSPECIFIED")
        missing_fields = []

        for section, content in rec.items():
            if isinstance(content, dict):
                for k, v in content.items():
                    if v is None:
                        missing_fields.append(f"{section}.{k}")
            elif content is None:
                missing_fields.append(section)

        if missing_fields:
            print(f"  - {date_str} [{quality}] 缺漏 {len(missing_fields)} 項: {', '.join(missing_fields)}")
        else:
            print(f"  - {date_str} [{quality}] ✅ 欄位完整（0 缺漏）")

    # 2. 計算有數值紀錄之指數區間高低點與累計跌幅
    print("\n📉 [2] 指數區間高低點與累計變化：")
    valid_closes = [
        (r["date"], r["key_levels"]["taiex_close"])
        for r in records
        if r.get("key_levels", {}).get("taiex_close") is not None
    ]
    valid_lows = [
        (r["date"], r["key_levels"]["taiex_low"])
        for r in records
        if r.get("key_levels", {}).get("taiex_low") is not None
    ]

    if len(valid_closes) >= 2:
        first_date, first_close = valid_closes[0]
        last_date, last_close = valid_closes[-1]
        diff_pts = last_close - first_close
        diff_pct = (diff_pts / first_close) * 100
        print(f"  - 區間收盤比較（{first_date} → {last_date}）：{first_close:,.2f} → {last_close:,.2f}（{diff_pts:+,.2f} 點 / {diff_pct:+.2f}%）")
    elif len(valid_closes) == 1:
        print(f"  - 目前僅有單日有效收盤價：{valid_closes[0][0]} 收 {valid_closes[0][1]:,.2f} 點")

    if valid_lows:
        min_date, min_low = min(valid_lows, key=lambda x: x[1])
        print(f"  - 紀錄中最低盤中低點：{min_low:,.2f} 點（發生於 {min_date}）")

    # 3. 計算融資餘額累計變化
    print("\n💳 [3] 集中市場融資餘額累計變化：")
    valid_margins = [
        (r["date"], r["credit_and_breadth"]["margin_balance_twd_100m"])
        for r in records
        if r.get("credit_and_breadth", {}).get("margin_balance_twd_100m") is not None
    ]
    daily_margin_changes = [
        (r["date"], r["credit_and_breadth"]["margin_daily_change_twd_100m"])
        for r in records
        if r.get("credit_and_breadth", {}).get("margin_daily_change_twd_100m") is not None
    ]

    if len(valid_margins) >= 2:
        m_start_date, m_start = valid_margins[0]
        m_end_date, m_end = valid_margins[-1]
        m_diff = m_end - m_start
        m_pct = (m_diff / m_start) * 100
        print(f"  - 融資餘額區間變化（{m_start_date} → {m_end_date}）：{m_start:,.2f} 億 → {m_end:,.2f} 億（{m_diff:+,.2f} 億 / {m_pct:+.2f}%）")

    if daily_margin_changes:
        sum_recorded_daily = sum(x[1] for x in daily_margin_changes)
        print(f"  - 已登錄交易日之單日融資增減加總（共 {len(daily_margin_changes)} 日）：{sum_recorded_daily:+,.2f} 億元")

    print("=" * 60)


if __name__ == "__main__":
    audit_and_summarize()

```

### 交接給其他 Agent 的一句話啟動指令

當你在 Cursor 或其他 Agent 環境建立好這個 Repo 後，只要輸入這句指令即可無縫啟動：

> 「請先閱讀 `SYSTEM_SPEC.md`，並執行 `python scripts/audit_market_history.py` 檢核 `data/market_history.json` 的目前狀態與缺漏欄位；接著根據最新交易日公開數據補齊或新增當日紀錄，產出符合規範的結構分析報告。」
