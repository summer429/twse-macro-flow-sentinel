"""T1–T7 深度推理觸發檢查（對齊 docs/MODEL_ROUTING.md）。

用法：
  py -3 scripts/check_deep_triggers.py
  py -3 scripts/check_deep_triggers.py --date 2026-12-11 --session POST_MARKET
  py -3 scripts/check_deep_triggers.py --json
  py -3 scripts/check_deep_triggers.py --all

結束碼：命中任一觸發 → 1；未命中 → 0；錯誤 → 2。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "market_history.json"

# 閾值（與 MODEL_ROUTING 一致）
US10Y_RED = 4.80
US10Y_BPS_ABS = 10
USD_TWD_RED = 33.00
USD_TWD_CENTS_ABS = 10
TX_NET_OI_SHORT = -85_000
SPOT_STREAK_SELL = -5
LIMIT_DOWN_MIN = 100
MARGIN_DAILY_DROP = -50.0
TAIEX_DROP_PCT = -3.0


def _get(rec: dict, *keys: str) -> Any:
    cur: Any = rec
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _prev_record_lows(records: list[dict], current: dict) -> list[float]:
    """早於當下記錄之有效 taiex_low。"""
    cur_date = current.get("date", "")
    cur_session = current.get("session", "")
    lows: list[float] = []
    for rec in records:
        if (rec.get("date", ""), rec.get("session", "")) >= (cur_date, cur_session):
            continue
        low = _get(rec, "key_levels", "taiex_low")
        if low is not None:
            lows.append(float(low))
    return lows


def evaluate_triggers(rec: dict, records: list[dict]) -> tuple[list[dict], list[dict]]:
    """回傳 (命中清單, 因缺值略過清單)。"""
    hits: list[dict] = []
    skipped: list[dict] = []

    def skip(tid: str, reason: str) -> None:
        skipped.append({"id": tid, "reason": reason})

    # T1
    us10y = _get(rec, "rates", "us10y_yield_pct")
    us10y_bps = _get(rec, "rates", "us10y_daily_change_bps")
    if us10y is None and us10y_bps is None:
        skip("T1", "rates.us10y_* 皆為 null")
    else:
        parts = []
        hit = False
        if us10y is not None and float(us10y) >= US10Y_RED:
            hit = True
            parts.append(f"us10y_yield_pct={us10y} >= {US10Y_RED}")
        if us10y_bps is not None and abs(float(us10y_bps)) >= US10Y_BPS_ABS:
            hit = True
            parts.append(f"|us10y_daily_change_bps|={abs(float(us10y_bps))} >= {US10Y_BPS_ABS}")
        if hit:
            hits.append(
                {
                    "id": "T1",
                    "title": "利率錨點",
                    "detail": "；".join(parts),
                    "values": {"us10y_yield_pct": us10y, "us10y_daily_change_bps": us10y_bps},
                }
            )

    # T2
    usd_twd = _get(rec, "fx", "usd_twd_close")
    usd_cents = _get(rec, "fx", "usd_twd_change_cents")
    if usd_twd is None and usd_cents is None:
        skip("T2", "fx.usd_twd_* 皆為 null")
    else:
        parts = []
        hit = False
        if usd_twd is not None and float(usd_twd) >= USD_TWD_RED:
            hit = True
            parts.append(f"usd_twd_close={usd_twd} >= {USD_TWD_RED}")
        if usd_cents is not None and abs(float(usd_cents)) >= USD_TWD_CENTS_ABS:
            hit = True
            parts.append(f"|usd_twd_change_cents|={abs(float(usd_cents))} >= {USD_TWD_CENTS_ABS}")
        if hit:
            hits.append(
                {
                    "id": "T2",
                    "title": "匯率資金",
                    "detail": "；".join(parts),
                    "values": {"usd_twd_close": usd_twd, "usd_twd_change_cents": usd_cents},
                }
            )

    # T3
    tx_oi = _get(rec, "institutional_flows", "foreign_tx_net_oi_contracts")
    if tx_oi is None:
        skip("T3", "foreign_tx_net_oi_contracts 為 null")
    elif float(tx_oi) <= TX_NET_OI_SHORT:
        hits.append(
            {
                "id": "T3",
                "title": "外資台指期淨空",
                "detail": f"foreign_tx_net_oi_contracts={tx_oi} <= {TX_NET_OI_SHORT}",
                "values": {"foreign_tx_net_oi_contracts": tx_oi},
            }
        )

    # T4
    streak = _get(rec, "institutional_flows", "foreign_spot_streak_days")
    if streak is None:
        skip("T4", "foreign_spot_streak_days 為 null")
    elif float(streak) <= SPOT_STREAK_SELL:
        hits.append(
            {
                "id": "T4",
                "title": "外資現貨連賣",
                "detail": f"foreign_spot_streak_days={streak} <= {SPOT_STREAK_SELL}",
                "values": {"foreign_spot_streak_days": streak},
            }
        )

    # T5
    limit_down = _get(rec, "credit_and_breadth", "total_limit_down_stocks")
    if limit_down is None:
        skip("T5", "total_limit_down_stocks 為 null")
    elif float(limit_down) >= LIMIT_DOWN_MIN:
        hits.append(
            {
                "id": "T5",
                "title": "兩市跌停家數",
                "detail": f"total_limit_down_stocks={limit_down} >= {LIMIT_DOWN_MIN}",
                "values": {"total_limit_down_stocks": limit_down},
            }
        )

    # T6
    margin_chg = _get(rec, "credit_and_breadth", "margin_daily_change_twd_100m")
    if margin_chg is None:
        skip("T6", "margin_daily_change_twd_100m 為 null")
    elif float(margin_chg) <= MARGIN_DAILY_DROP:
        hits.append(
            {
                "id": "T6",
                "title": "融資單日大減",
                "detail": f"margin_daily_change_twd_100m={margin_chg} <= {MARGIN_DAILY_DROP}",
                "values": {"margin_daily_change_twd_100m": margin_chg},
            }
        )

    # T7
    chg_pct = _get(rec, "key_levels", "taiex_change_pct")
    close = _get(rec, "key_levels", "taiex_close")
    low = _get(rec, "key_levels", "taiex_low")
    prev_lows = _prev_record_lows(records, rec)
    prior_min_low = min(prev_lows) if prev_lows else None

    t7_parts = []
    t7_hit = False
    if chg_pct is not None and float(chg_pct) <= TAIEX_DROP_PCT:
        t7_hit = True
        t7_parts.append(f"taiex_change_pct={chg_pct} <= {TAIEX_DROP_PCT}")
    if prior_min_low is not None:
        broken = []
        if low is not None and float(low) < prior_min_low:
            broken.append(f"taiex_low={low}")
        if close is not None and float(close) < prior_min_low:
            broken.append(f"taiex_close={close}")
        if broken:
            t7_hit = True
            t7_parts.append(
                f"{'／'.join(broken)} 跌破前次紀錄低點 {prior_min_low}"
            )
    elif chg_pct is None and close is None and low is None:
        skip("T7", "key_levels 指數欄位不足且無前次低點可比")

    if t7_hit:
        hits.append(
            {
                "id": "T7",
                "title": "指數急跌或破底",
                "detail": "；".join(t7_parts),
                "values": {
                    "taiex_change_pct": chg_pct,
                    "taiex_close": close,
                    "taiex_low": low,
                    "prior_min_low": prior_min_low,
                },
            }
        )

    return hits, skipped


def select_record(
    records: list[dict], date: str | None, session: str | None
) -> dict:
    if not records:
        raise ValueError("records 為空")

    sorted_recs = sorted(
        records, key=lambda r: (r.get("date", ""), r.get("session", ""))
    )

    if date:
        matched = [r for r in sorted_recs if r.get("date") == date]
        if session:
            matched = [r for r in matched if r.get("session") == session]
        if not matched:
            raise ValueError(f"找不到 date={date} session={session or '*'}")
        return matched[-1]

    if session:
        matched = [r for r in sorted_recs if r.get("session") == session]
        if not matched:
            raise ValueError(f"找不到 session={session}")
        return matched[-1]

    return sorted_recs[-1]


def build_result(rec: dict, records: list[dict]) -> dict:
    hits, skipped = evaluate_triggers(rec, records)
    deep = len(hits) > 0
    return {
        "date": rec.get("date"),
        "session": rec.get("session"),
        "data_quality": rec.get("data_quality"),
        "deep_reasoning_recommended": deep,
        "deep_reasoning_label": (
            f"深度推理：是（觸發：{', '.join(h['id'] for h in hits)}）"
            if deep
            else "深度推理：否"
        ),
        "triggered": hits,
        "triggered_ids": [h["id"] for h in hits],
        "skipped": skipped,
    }


def print_human(result: dict) -> None:
    print("=" * 60)
    print("T1–T7 深度推理觸發檢查")
    print("=" * 60)
    print(
        f"基準：{result['date']} {result['session']} "
        f"[{result.get('data_quality', 'UNSPECIFIED')}]"
    )
    print(result["deep_reasoning_label"])
    print()
    if result["triggered"]:
        print("[命中]")
        for hit in result["triggered"]:
            print(f"  - {hit['id']} {hit['title']}：{hit['detail']}")
    else:
        print("[命中] （無）")
    print()
    if result["skipped"]:
        print("[因缺值略過]")
        for item in result["skipped"]:
            print(f"  - {item['id']}：{item['reason']}")
    print("=" * 60)


def main() -> int:
    parser = argparse.ArgumentParser(description="檢查 T1–T7 深度推理觸發條件")
    parser.add_argument("--date", help="指定 date（YYYY-MM-DD）")
    parser.add_argument("--session", help="指定 session（PRE_MARKET / POST_MARKET）")
    parser.add_argument("--json", action="store_true", help="輸出 JSON")
    parser.add_argument(
        "--all",
        action="store_true",
        help="檢查全部 records（任一命中則結束碼 1）",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=DATA_PATH,
        help="market_history.json 路徑",
    )
    args = parser.parse_args()

    if not args.data.exists():
        print(f"[ERROR] 找不到檔案: {args.data}", file=sys.stderr)
        return 2

    with args.data.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    records = payload.get("records", [])
    if not records:
        print("[WARN] records 陣列為空。", file=sys.stderr)
        return 2

    try:
        if args.all:
            results = []
            any_hit = False
            for rec in sorted(
                records, key=lambda r: (r.get("date", ""), r.get("session", ""))
            ):
                result = build_result(rec, records)
                results.append(result)
                any_hit = any_hit or result["deep_reasoning_recommended"]
                if not args.json:
                    print_human(result)
                    print()
            if args.json:
                print(json.dumps({"results": results}, ensure_ascii=False, indent=2))
            return 1 if any_hit else 0

        rec = select_record(records, args.date, args.session)
        result = build_result(rec, records)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_human(result)
        return 1 if result["deep_reasoning_recommended"] else 0
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
