#!/usr/bin/env python3
"""T+1/T+3 backtest from rec_YYYYMMDD.json recommendations.

Usage:
    python3 scripts/backtest.py --from-file data/rec_20260704.json
    python3 scripts/backtest.py --from-file data/rec_20260704.json --html
"""

import argparse
import json
import sqlite3
import sys
import datetime
from pathlib import Path
from collections import defaultdict

BASE_DIR = Path("/mnt/e/CodeBuddywork")
DB_PATH = Path("/mnt/e/ai-shared-vault/stock-data/tdx_kline.db")
REPORT_DIR = BASE_DIR / "reports"


def get_conn():
    return sqlite3.connect(str(DB_PATH))


def next_trading_dates(cursor, base_date: int, n: int):
    """Return the Nth trading date after base_date (inclusive of base_date? No - strictly after)."""
    cursor.execute(
        "SELECT DISTINCT trade_date FROM daily_kline WHERE trade_date > ? ORDER BY trade_date ASC",
        (base_date,),
    )
    dates = [row[0] for row in cursor.fetchall()]
    if len(dates) >= n:
        return dates[n - 1]  # 1-indexed to 0-indexed
    return None


def get_close_price(cursor, code: str, trade_date: int):
    cursor.execute(
        "SELECT close FROM daily_kline WHERE code=? AND trade_date=?",
        (code, trade_date),
    )
    row = cursor.fetchone()
    return row[0] if row else None


def date_to_str(d: int):
    return datetime.datetime.strptime(str(d), "%Y%m%d").strftime("%Y-%m-%d")


def run_backtest(from_file: str, generate_html: bool = False):
    rec_path = Path(from_file)
    if not rec_path.is_absolute():
        rec_path = BASE_DIR / from_file

    if not rec_path.exists():
        print(f"[ERROR] File not found: {rec_path}", file=sys.stderr)
        sys.exit(1)

    with open(rec_path, "r", encoding="utf-8") as f:
        recs = json.load(f)

    if not recs:
        print("[ERROR] Empty recommendations file.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(recs)} recommendations from {rec_path.name}")

    conn = get_conn()
    cursor = conn.cursor()

    results = []
    missing_t1 = 0
    missing_t3 = 0

    for rec in recs:
        code = rec["code"]
        name = rec.get("name", "")
        rec_date = rec.get("rec_date") or rec.get("date", 0)
        gs_score = rec.get("gs_score", rec.get("score", 0))

        # Entry price: use 'close' from rec if available, else query DB for rec_date close
        entry_price = rec.get("close") or rec.get("entry_price")
        if entry_price is None:
            entry_price = get_close_price(cursor, code, rec_date)

        if entry_price is None:
            continue

        # T+1 price
        t1_date = next_trading_dates(cursor, rec_date, 1)
        t1_close = get_close_price(cursor, code, t1_date) if t1_date else None

        # T+3 price
        t3_date = next_trading_dates(cursor, rec_date, 3)
        t3_close = get_close_price(cursor, code, t3_date) if t3_date else None

        t1_return = (t1_close / entry_price - 1) * 100 if t1_close else None
        t3_return = (t3_close / entry_price - 1) * 100 if t3_close else None

        if t1_close is None:
            missing_t1 += 1
        if t3_close is None:
            missing_t3 += 1

        results.append(
            {
                "code": code,
                "name": name,
                "rec_date": rec_date,
                "gs_score": gs_score,
                "entry_price": entry_price,
                "t1_date": t1_date,
                "t1_close": t1_close,
                "t1_return": t1_return,
                "t3_date": t3_date,
                "t3_close": t3_close,
                "t3_return": t3_return,
            }
        )

    conn.close()

    # Calculate stats
    valid_t1 = [r for r in results if r["t1_return"] is not None]
    valid_t3 = [r for r in results if r["t3_return"] is not None]

    t1_wins = [r for r in valid_t1 if r["t1_return"] > 0]
    t3_wins = [r for r in valid_t3 if r["t3_return"] > 0]

    print(f"\n{'='*70}")
    print(f"  T+1/T+3 BACKTEST RESULTS")
    print(f"  Source: {rec_path.name} ({len(recs)} recs)")
    print(f"{'='*70}")

    print(f"\n  T+1 Stats (next trading day):")
    if valid_t1:
        print(f"    Samples: {len(valid_t1)} | Missing: {missing_t1}")
        print(f"    Win Rate: {len(t1_wins)/len(valid_t1)*100:.1f}% ({len(t1_wins)}/{len(valid_t1)})")
        print(f"    Avg Return: {sum(r['t1_return'] for r in valid_t1)/len(valid_t1):.2f}%")
        print(f"    Max Gain: {max(r['t1_return'] for r in valid_t1):.2f}%")
        print(f"    Max Loss: {min(r['t1_return'] for r in valid_t1):.2f}%")
    else:
        print(f"    No T+1 data available (missing: {missing_t1})")

    print(f"\n  T+3 Stats (3rd trading day after):")
    if valid_t3:
        print(f"    Samples: {len(valid_t3)} | Missing: {missing_t3}")
        print(f"    Win Rate: {len(t3_wins)/len(valid_t3)*100:.1f}% ({len(t3_wins)}/{len(valid_t3)})")
        print(f"    Avg Return: {sum(r['t3_return'] for r in valid_t3)/len(valid_t3):.2f}%")
        print(f"    Max Gain: {max(r['t3_return'] for r in valid_t3):.2f}%")
        print(f"    Max Loss: {min(r['t3_return'] for r in valid_t3):.2f}%")
    else:
        print(f"    No T+3 data available (missing: {missing_t3})")

    # Detail table
    print(f"\n  {'Code':<10} {'Name':<10} {'Rec Date':<10} {'Entry':>8} {'T+1 Close':>10} {'T+1%':>8} {'T+3 Close':>10} {'T+3%':>8}")
    print(f"  {'-'*74}")
    for r in results:
        t1_str = f"{r['t1_close']:>10.2f}" if r["t1_close"] else "       N/A"
        t1p_str = f"{r['t1_return']:>+7.2f}%" if r["t1_return"] is not None else "    N/A"
        t3_str = f"{r['t3_close']:>10.2f}" if r["t3_close"] else "       N/A"
        t3p_str = f"{r['t3_return']:>+7.2f}%" if r["t3_return"] is not None else "    N/A"
        print(f"  {r['code']:<10} {r['name']:<10} {date_to_str(r['rec_date']):<10} {r['entry_price']:>8.2f} {t1_str} {t1p_str} {t3_str} {t3p_str}")

    if generate_html:
        generate_html_report(rec_path, results, valid_t1, valid_t3)
    else:
        print(f"\n  Tip: add --html to generate HTML report")


def generate_html_report(rec_path, results, valid_t1, valid_t3):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = REPORT_DIR / f"backtest_{rec_path.stem}_{timestamp}.html"

    t1_win_rate = len([r for r in valid_t1 if r["t1_return"] > 0]) / len(valid_t1) * 100 if valid_t1 else 0
    t3_win_rate = len([r for r in valid_t3 if r["t3_return"] > 0]) / len(valid_t3) * 100 if valid_t3 else 0
    t1_avg = sum(r["t1_return"] for r in valid_t1) / len(valid_t1) if valid_t1 else 0
    t3_avg = sum(r["t3_return"] for r in valid_t3) / len(valid_t3) if valid_t3 else 0
    t1_max = max(r["t1_return"] for r in valid_t1) if valid_t1 else 0
    t1_min = min(r["t1_return"] for r in valid_t1) if valid_t1 else 0
    t3_max = max(r["t3_return"] for r in valid_t3) if valid_t3 else 0
    t3_min = min(r["t3_return"] for r in valid_t3) if valid_t3 else 0

    sort_by = "t3_return"
    sorted_results = sorted(results, key=lambda r: r.get(sort_by) if r.get(sort_by) is not None else -999, reverse=True)

    rows_html = ""
    for i, r in enumerate(sorted_results):
        color_t1 = "green" if (r["t1_return"] or 0) > 0 else ("red" if r["t1_return"] is not None else "gray")
        color_t3 = "green" if (r["t3_return"] or 0) > 0 else ("red" if r["t3_return"] is not None else "gray")
        t1_val = f"{r['t1_return']:+.2f}%" if r["t1_return"] is not None else "N/A"
        t3_val = f"{r['t3_return']:+.2f}%" if r["t3_return"] is not None else "N/A"
        rows_html += f"""<tr>
            <td>{i+1}</td>
            <td>{r['code']}</td>
            <td>{r['name']}</td>
            <td>{date_to_str(r['rec_date'])}</td>
            <td>{r['entry_price']:.2f}</td>
            <td style="color:{color_t1}">{t1_val}</td>
            <td style="color:{color_t3}">{t3_val}</td>
            <td>{r['gs_score']}</td>
        </tr>\n"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>T+1/T+3 回测报告 - {rec_path.stem}</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Microsoft YaHei', sans-serif; margin: 20px; background: #f5f5f5; }}
.container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
h1 {{ color: #333; border-bottom: 2px solid #1890ff; padding-bottom: 10px; }}
h2 {{ color: #555; margin-top: 25px; }}
.stats {{ display: flex; gap: 20px; flex-wrap: wrap; }}
.stat-card {{ background: #fafafa; border: 1px solid #e8e8e8; border-radius: 6px; padding: 15px 20px; min-width: 150px; }}
.stat-card .label {{ font-size: 12px; color: #888; }}
.stat-card .value {{ font-size: 24px; font-weight: bold; color: #333; margin-top: 5px; }}
.stat-card .value.green {{ color: #52c41a; }}
.stat-card .value.red {{ color: #f5222d; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
th {{ background: #fafafa; padding: 10px; text-align: left; border-bottom: 2px solid #e8e8e8; }}
td {{ padding: 8px 10px; border-bottom: 1px solid #f0f0f0; }}
tr:hover {{ background: #e6f7ff; }}
.footer {{ margin-top: 30px; color: #999; font-size: 12px; text-align: center; }}
</style>
</head>
<body>
<div class="container">
<h1>T+1/T+3 回测报告</h1>
<p>数据源: {rec_path.name} | 生成时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>

<h2>T+1 表现（次日）</h2>
<div class="stats">
<div class="stat-card"><div class="label">样本数</div><div class="value">{len(valid_t1)}</div></div>
<div class="stat-card"><div class="label">胜率</div><div class="value {'green' if t1_win_rate>=50 else 'red'}">{t1_win_rate:.1f}%</div></div>
<div class="stat-card"><div class="label">平均收益</div><div class="value {'green' if t1_avg>=0 else 'red'}">{t1_avg:+.2f}%</div></div>
<div class="stat-card"><div class="label">最大盈利</div><div class="value green">{t1_max:+.2f}%</div></div>
<div class="stat-card"><div class="label">最大亏损</div><div class="value red">{t1_min:+.2f}%</div></div>
</div>

<h2>T+3 表现（第3个交易日）</h2>
<div class="stats">
<div class="stat-card"><div class="label">样本数</div><div class="value">{len(valid_t3)}</div></div>
<div class="stat-card"><div class="label">胜率</div><div class="value {'green' if t3_win_rate>=50 else 'red'}">{t3_win_rate:.1f}%</div></div>
<div class="stat-card"><div class="label">平均收益</div><div class="value {'green' if t3_avg>=0 else 'red'}">{t3_avg:+.2f}%</div></div>
<div class="stat-card"><div class="label">最大盈利</div><div class="value green">{t3_max:+.2f}%</div></div>
<div class="stat-card"><div class="label">最大亏损</div><div class="value red">{t3_min:+.2f}%</div></div>
</div>

<h2>详细记录（按T+3收益排序）</h2>
<table>
<thead>
<tr><th>#</th><th>代码</th><th>名称</th><th>推荐日期</th><th>买入价</th><th>T+1收益</th><th>T+3收益</th><th>评分</th></tr>
</thead>
<tbody>
{rows_html}
</tbody>
</table>

<div class="footer">Generated by backtest.py -- Hermes/TdxClaw 回测系统</div>
</div>
</body>
</html>"""

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"\n  HTML report saved: {html_path}")


def main():
    parser = argparse.ArgumentParser(description="T+1/T+3 backtest from rec JSON")
    parser.add_argument("--from-file", required=True, help="Path to rec_YYYYMMDD.json file")
    parser.add_argument("--html", action="store_true", help="Generate HTML report")
    args = parser.parse_args()

    run_backtest(from_file=args.from_file, generate_html=args.html)


if __name__ == "__main__":
    main()
