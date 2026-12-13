import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "market_history.json"

# 核心監控欄位（缺漏時優先提示）
CORE_FIELDS = [
    "rates.us10y_yield_pct",
    "fx.usd_twd_close",
    "institutional_flows.foreign_spot_net_twd_100m",
    "institutional_flows.foreign_tx_net_oi_contracts",
    "institutional_flows.futures_spot_basis_pts",
    "credit_and_breadth.margin_balance_twd_100m",
    "credit_and_breadth.margin_daily_change_twd_100m",
    "credit_and_breadth.total_limit_down_stocks",
    "credit_and_breadth.taiex_turnover_twd_100m",
    "key_levels.taiex_close",
    "key_levels.taiex_low",
    "key_levels.tsmc_2330_close",
]


def _get_path(rec: dict, dotted: str):
    cur = rec
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _collect_nulls(rec: dict, prefix: str = "") -> list[str]:
    missing: list[str] = []
    for key, value in rec.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            missing.extend(_collect_nulls(value, path))
        elif value is None:
            missing.append(path)
    return missing


def audit_and_summarize(file_path: Path = DATA_PATH) -> None:
    if not file_path.exists():
        print(f"[ERROR] 找不到檔案: {file_path}")
        return

    with file_path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    schema = payload.get("schema_version", "UNSPECIFIED")
    tz = payload.get("timezone", "UNSPECIFIED")
    records = payload.get("records", [])
    if not records:
        print("[WARN] records 陣列為空。")
        return

    records.sort(key=lambda r: (r.get("date", ""), r.get("session", "")))

    print("=" * 60)
    print(f"市場歷史資料庫檢核報告（共 {len(records)} 筆紀錄）")
    print(f"schema_version={schema}  timezone={tz}")
    print("=" * 60)

    print("\n[1] 缺漏欄位（null）清查：")
    for rec in records:
        date_str = rec.get("date", "UNKNOWN")
        session = rec.get("session", "UNSPECIFIED")
        quality = rec.get("data_quality", "UNSPECIFIED")
        missing_fields = _collect_nulls(rec)
        core_missing = [f for f in CORE_FIELDS if _get_path(rec, f) is None]

        if missing_fields:
            print(
                f"  - {date_str} {session} [{quality}] "
                f"缺漏 {len(missing_fields)} 項（核心 {len(core_missing)}）："
                f"{', '.join(missing_fields)}"
            )
        else:
            print(f"  - {date_str} {session} [{quality}] 欄位完整（0 缺漏）")

    print("\n[2] 指數區間高低點與累計變化：")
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
        print(
            f"  - 區間收盤比較（{first_date} → {last_date}）："
            f"{first_close:,.2f} → {last_close:,.2f}"
            f"（{diff_pts:+,.2f} 點 / {diff_pct:+.2f}%）"
        )
    elif len(valid_closes) == 1:
        print(
            f"  - 目前僅有單日有效收盤價："
            f"{valid_closes[0][0]} 收 {valid_closes[0][1]:,.2f} 點"
        )
    else:
        print("  - 無有效收盤價可比較")

    if valid_lows:
        min_date, min_low = min(valid_lows, key=lambda x: x[1])
        print(f"  - 紀錄中最低盤中低點：{min_low:,.2f} 點（發生於 {min_date}）")

    print("\n[3] 集中市場融資餘額累計變化：")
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
        print(
            f"  - 融資餘額區間變化（{m_start_date} → {m_end_date}）："
            f"{m_start:,.2f} 億 → {m_end:,.2f} 億"
            f"（{m_diff:+,.2f} 億 / {m_pct:+.2f}%）"
        )
    elif len(valid_margins) == 1:
        print(
            f"  - 目前僅有單日有效融資餘額："
            f"{valid_margins[0][0]} = {valid_margins[0][1]:,.2f} 億"
        )
    else:
        print("  - 無有效融資餘額可比較")

    if daily_margin_changes:
        sum_recorded_daily = sum(x[1] for x in daily_margin_changes)
        print(
            f"  - 已登錄交易日之單日融資增減加總"
            f"（共 {len(daily_margin_changes)} 日）："
            f"{sum_recorded_daily:+,.2f} 億元"
        )

    print("\n[4] 最新一筆基準摘要：")
    latest = records[-1]
    kl = latest.get("key_levels", {})
    rates = latest.get("rates", {})
    fx = latest.get("fx", {})
    inst = latest.get("institutional_flows", {})
    print(
        f"  - {latest.get('date')} {latest.get('session')} "
        f"[{latest.get('data_quality', 'UNSPECIFIED')}]"
    )
    print(
        f"  - US10Y={rates.get('us10y_yield_pct')}  "
        f"USD/TWD={fx.get('usd_twd_close')}  "
        f"TX淨OI={inst.get('foreign_tx_net_oi_contracts')}  "
        f"TAIEX收={kl.get('taiex_close')}"
    )

    print("=" * 60)


if __name__ == "__main__":
    audit_and_summarize()
