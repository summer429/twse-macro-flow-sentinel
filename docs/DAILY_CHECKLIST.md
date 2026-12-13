# DAILY_CHECKLIST.md — 每日／每週待辦（人工與 Agent／自動化）

時區：`Asia/Taipei`。休市日跳過盤中相關步驟，僅可做資料維護或週覆盤準備。

執行引擎切換見 `docs/MODEL_ROUTING.md`。

---

## A. 你（人工）每日待辦

### A1. 盤前（目標 08:30 CST）

- [ ] 確認今日是否為台股交易日；若否 → 標記休市，不新增 `POST_MARKET` 收盤假設。
- [ ] 開啟／確認自動化或半自動流程已觸發（或手動呼叫 Agent）。
- [ ] 快速掃一眼盤前報告：`date`／`session=PRE_MARKET`／`深度推理：否|是` 是否正確。
- [ ] 若報告標 `深度推理：是` → 確認觸發 ID（T1–T7）合理；必要時排旗艦覆盤（可不在盤前完成）。

### A2. 盤後（目標 20:00 CST）

- [ ] 確認官方／可查證來源已更新（指數、外資、匯率、融資等）。
- [ ] 檢視盤後報告與 JSON 已歸檔：`reports/YYYY-MM-DD_POST_MARKET.md`。
- [ ] 確認 `data/market_history.json` 已 append／覆寫當日紀錄，且含 `data_quality`。
- [ ] 查看 audit 結果：當日核心缺漏是否可接受；不可接受則標記待補，**禁止用 0 填**。
- [ ] 確認已跑 `py -3 scripts/check_deep_triggers.py`；結束碼 1 → 排程「深度覆盤＋反方審計」（當日或次日盤前前完成）。

### A3. 你每週五（或極端行情加開）

- [ ] 匯總本週新增 records＋各日 audit 摘要。
- [ ] 啟動深度推理覆盤（四大賣壓竭盡硬指標是否鬆動）。
- [ ] 另開乾淨對話做反方審計。
- [ ] 決定是否改 `SYSTEM_SPEC` 規則（若要改 → 交給 Coding Agent，勿只改口頭習慣）。

### A4. 你可設定的自動化／半自動化開關

| 項目 | 建議型態 | 備註 |
| --- | --- | --- |
| 08:30／20:00 提醒或觸發 Agent | 排程（系統工作排程／CI cron／Cursor Automations） | 休市日 skip |
| 跑 `py -3 scripts/audit_market_history.py` | 全自動 | 寫入 JSON 後強制執行 |
| 蒐集公開數據 | 半自動（你貼來源或腳本抓） | 來源需可標 SUCCESS／FALLBACK |
| 產出報告＋JSON | Agent（日常主力） | 受 MODEL_ROUTING 約束 |
| 寫回 repo／commit | 半自動（你核准後 Agent commit） | 勿自動 push 機密 |
| 旗艦覆盤 | 手動核准後觸發 | 必須先通過 T1–T7 或週五例外 |

---

## B. Agent 每日待辦（可直接當 Automation Prompt）

### B1. 盤前 Job — `PRE_MARKET`

```text
1. 讀 SYSTEM_SPEC.md、docs/MODEL_ROUTING.md、docs/DAILY_CHECKLIST.md
2. 讀 data/market_history.json；記錄最新基準日
3. 執行：py -3 scripts/audit_market_history.py
   （可選）將 stdout 存成 reports/YYYY-MM-DD_PRE_MARKET.audit.txt
4. 判斷今日是否交易日；非交易日則輸出「休市／沿用基準日」說明後結束
5. 蒐集盤前可查證數據；未公布填 null；標 data_quality；必要時先寫入 JSON
6. 執行：py -3 scripts/check_deep_triggers.py
   報告標頭直接引用腳本的 deep_reasoning_label（禁止模型自行勾選 T1–T7）
7. 用 reports/_template_trend_log.md 產出 reports/YYYY-MM-DD_PRE_MARKET.md
   - [AUDIT] 只貼腳本數字
   - [INTERPRETATION] 只做結構解讀與燈號
   - 禁止心算與估算
8. 產出單日 JSON（session=PRE_MARKET）；同日同時段則覆寫 market_history.json
9. 再跑一次 audit；若新增缺漏屬預期則維持 null
10. 回傳：報告路徑、是否觸發深度推理、audit 摘要
```

### B2. 盤後 Job — `POST_MARKET`

```text
1. 同 B1 步驟 1–3（session 改為 POST_MARKET）
2. 蒐集已結算／可查證收盤數據；缺漏 null；禁止把未公布當 0
3. 單日 JSON 寫入 data/market_history.json（含 data_quality）
4. 再跑 audit；可選存 reports/YYYY-MM-DD_POST_MARKET.audit.txt
5. 執行：py -3 scripts/check_deep_triggers.py
   （可選）py -3 scripts/check_deep_triggers.py --json > reports/YYYY-MM-DD_POST_MARKET.triggers.json
6. 產出 reports/YYYY-MM-DD_POST_MARKET.md（含 AUDIT／INTERPRETATION／燈號）
   標頭直接引用 deep_reasoning_label
7. 若結束碼為 1：回傳「建議啟動深度覆盤」與 triggered_ids；本 Job 不自動改用旗艦重跑填表
8. 回傳：報告路徑、觸發清單、JSON 是否已寫入、audit 摘要
```

### B3. 觸發日／週五 Job — `DEEP_REVIEW`（須人工或規則核准後跑）

```text
前置：已有當日或本週 POST_MARKET 資料 + audit 摘要
1. 新開對話；只載入 SYSTEM_SPEC、相關 records、audit 摘要、MODEL_ROUTING
2. 深度推理：連鎖推演、燈號覆核、四大硬指標是否鬆動
3. 另開第二對話：反方審計（專找日期錯置、混用時點、不該出現的數字）
4. 產出 reports/YYYY-MM-DD_DEEP_REVIEW.md（或週報 YYYY-Www_DEEP_REVIEW.md）
5. 不得重算 AUDIT 數字；發現數據錯誤則開 Coding 任務修正 JSON／腳本
```

### B4. 工程維護 Job — `REPO_MAINT`（非每日，按需）

```text
1. 依需求修改 SYSTEM_SPEC.md / scripts/*.py / data/market_history.json
2. 缺漏維持 null；不擅自改 Schema 除非規格同步更新
3. 執行 audit；失敗則修復至通過
4. 用臨時對話做零歷史 Prompt 測試（可選）
5. 僅在使用者要求時 commit／push
```

---

## C. 最小自動化管線（建議實作順序）

1. **P0**：排程每日 08:30／20:00 提醒＋一鍵跑 audit（全自動）。
2. **P1**：半自動 Agent Job B1／B2（你提供當日數據來源或核准抓取結果）。
3. **P2**：已具備 `scripts/check_deep_triggers.py`；盤後 Job 強制執行並引用 `deep_reasoning_label`。
4. **P3**：核准後才跑 B3 深度覆盤；反方審計固定第二對話。
5. **P4**：audit／triggers 輸出落盤 `reports/*.audit.txt`、`reports/*.triggers.json`。

---

## D. 完成定義（DoD）— 單日循環

- [ ] 對應 `session` 的報告已存在於 `reports/`
- [ ] `market_history.json` 有當日紀錄且含 `data_quality`
- [ ] audit 已執行且摘要可追溯
- [ ] 報告含 `深度推理：否|是` 與燈號
- [ ] 數值來源可分為查證欄位或 `[AUDIT]`，無模型心算痕跡
