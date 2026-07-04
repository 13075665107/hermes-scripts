#!/usr/bin/env python3
"""Factor win rate analysis from all rec_*.json files.

Usage:
    python3 scripts/factor_winrate.py
    python3 scripts/factor_winrate.py --html
"""

import argparse
import json
import sqlite3
import sys
import datetime
from pathlib import Path
from collections import defaultdict

BASE_DIR = Path("/mnt/e/CodeBuddywork")
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path("/mnt/e/ai-shared-vault/stock-data/tdx_kline.db")
REPORT_DIR = BASE_DIR / "reports"

# Known factor names that may appear in rec JSON
FACTOR_PATTERNS = [
    *[f"F{i}" for i in range(1, 33)],  # F1-F32
    "LS",           # 龙虎榜信号
    "KlinePattern",  # K线形态
    "TrendType",    # 趋势类型
    "VolumePattern", # 量价形态
    "MACD",         # MACD信号
    "KDJ",          # KDJ信号
    "RSI",          # RSI信号
    "Boll",         # 布林带信号
    "MA",           # 均线信号
    "GS_L2",        # GS二级评级
    "GS_L3",        # GS三级评级
]

# Factor display names
FACTOR_NAMES = {
    **{f"F{i}": f"因子F{i}" for i in range(1, 33)},
    "LS": "龙虎榜",
    "KlinePattern": "K线形态",
    "TrendType": "趋势类型",
    "VolumePattern": "量价形态",
    "MACD": "MACD",
    "KDJ": "KDJ",
    "RSI": "RSI",
    "Boll": "布林带",
    "MA": "均线",
}


def get_conn():
    return sqlite3.connect(str(DB_PATH))


def date_to_str(d: int):
    return datetime.datetime.strptime(str(d), "%Y%m%d").strftime("%Y-%m-%d")


def next_trading_date(cursor, base_date: int, n: int):
    """Return Nth trading date after base_date."""
    cursor.execute(
        "SELECT DISTINCT trade_date FROM daily_kline WHERE trade_date > ? ORDER BY trade_date ASC",
        (base_date,),
    )
    dates = [row[0] for row in cursor.fetchall()]
    if len(dates) >= n:
        return dates[n - 1]
    return None


def get_close_price(cursor, code: str, trade_date: int):
    cursor.execute(
        "SELECT close FROM daily_kline WHERE code=? AND trade_date=?",
        (code, trade_date),
    )
    row = cursor.fetchone()
    return row[0] if row else None


def load_all_recs():
    """Load all rec_*.json files, return list of merged records with filename source."""
    all_recs = []
    files = sorted(DATA_DIR.glob("rec_*.json"))
    if not files:
        print("[ERROR] No rec_*.json files found in", str(DATA_DIR), file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(files)} rec files:")
    for fp in files:
        with open(fp, "r", encoding="utf-8") as f:
            data = json.load(f)
        print(f"  {fp.name}: {len(data)} records")
        for rec in data:
            rec["_source_file"] = fp.name
            all_recs.append(rec)

    print(f"Total: {len(all_recs)} records\n")
    return all_recs, files


def discover_factor_fields(recs):
    """Discover which factor fields exist in the data."""
    factor_fields = set()
    all_keys = set()

    for rec in recs:
        rec_keys = set(rec.keys()) - {"code", "name", "rec_date", "date", "score", "close", "entry_price", "_source_file"}
        all_keys.update(rec_keys)

    # Match known factor patterns
    for key in sorted(all_keys):
        for pattern in FACTOR_PATTERNS:
            if key == pattern or key.startswith(pattern):
                factor_fields.add(key)
                break
        else:
            # Unknown field - still include it as potential factor
            factor_fields.add(key)

    return sorted(factor_fields)


def compute_t3_returns(recs, conn):
    """Annotate records with T+3 returns from DB."""
    cursor = conn.cursor()
    annotated = []
    missing = 0

    for rec in recs:
        code = rec["code"]
        rec_date = rec.get("rec_date") or rec.get("date", 0)
        if not rec_date:
            continue

        entry_price = rec.get("close") or rec.get("entry_price")
        if entry_price is None:
            entry_price = get_close_price(cursor, code, rec_date)

        if entry_price is None:
            continue

        t3_date = next_trading_date(cursor, rec_date, 3)
        t3_close = get_close_price(cursor, code, t3_date) if t3_date else None

        t3_return = (t3_close / entry_price - 1) * 100 if t3_close else None
        if t3_return is None:
            missing += 1
            continue

        rec["_entry_price"] = entry_price
        rec["_t3_date"] = t3_date
        rec["_t3_return"] = t3_return
        annotated.append(rec)

    if missing > 0:
        print(f"  ({missing} records excluded due to missing T+3 data)")

    return annotated


def analyze_factors(recs_with_t3, factor_fields):
    """For each factor, calculate T+3 win rate at various thresholds."""
    results = []

    for factor in factor_fields:
        # Get values for this factor
        values = [r[factor] for r in recs_with_t3 if factor in r and r[factor] is not None]
        if not values:
            continue

        # Determine threshold type: numeric score or categorical
        is_numeric = all(isinstance(v, (int, float)) for v in values)

        if is_numeric:
            # Find reasonable thresholds: percentiles
            sorted_vals = sorted(values)
            n = len(sorted_vals)
            thresholds = set()
            for pct in [50, 60, 70, 80, 90]:
                idx = int(n * pct / 100)
                if idx < n:
                    thresholds.add(sorted_vals[idx])

            # Also add 0 as threshold for score-type factors
            thresholds.add(0)
            # Add some distribution thresholds
            thresholds.add(sorted_vals[-1])  # max
            thresholds.add(sorted_vals[0])   # min

            thresholds = sorted(thresholds)

            for thresh in thresholds:
                subset = [r for r in recs_with_t3 if factor in r and r[factor] is not None and r[factor] >= thresh]
                if len(subset) < 5:
                    continue
                wins = [r for r in subset if r["_t3_return"] > 0]
                win_rate = len(wins) / len(subset) * 100
                avg_return = sum(r["_t3_return"] for r in subset) / len(subset)
                results.append({
                    "factor": factor,
                    "display": FACTOR_NAMES.get(factor, factor),
                    "threshold": thresh,
                    "threshold_label": f">={thresh}",
                    "samples": len(subset),
                    "wins": len(wins),
                    "win_rate": win_rate,
                    "avg_return": avg_return,
                })
        else:
            # Categorical factor
            unique_vals = set(values)
            for val in sorted(unique_vals, key=str):
                if str(val).lower() in ("none", "null", ""):
                    continue
                subset = [r for r in recs_with_t3 if factor in r and r[factor] == val]
                if len(subset) < 5:
                    continue
                wins = [r for r in subset if r["_t3_return"] > 0]
                win_rate = len(wins) / len(subset) * 100
                avg_return = sum(r["_t3_return"] for r in subset) / len(subset)
                results.append({
                    "factor": factor,
                    "display": FACTOR_NAMES.get(factor, factor),
                    "threshold": val,
                    "threshold_label": f"={val}",
                    "samples": len(subset),
                    "wins": len(wins),
                    "win_rate": win_rate,
                    "avg_return": avg_return,
                })

    # Sort by win rate descending
    results.sort(key=lambda x: (-x["win_rate"], -x["samples"]))
    return results


def analyze_gs_grades(recs_with_t3):
    """Group win rates by GS L2 grade (G/N/S)."""
    grade_field = None
    for f in ["GS_L2", "gs_l2", "GSL2", "gs_grade", "GSGrade"]:
        if any(f in r for r in recs_with_t3):
            grade_field = f
            break

    if not grade_field:
        return None

    groups = defaultdict(list)
    for rec in recs_with_t3:
        grade = rec.get(grade_field)
        if grade is not None:
            groups[str(grade)].append(rec)

    results = []
    grade_display = {"G": "优秀(G)", "N": "中性(N)", "S": "差(S)", "g": "优秀(G)", "n": "中性(N)", "s": "差(S)"}

    for grade in sorted(groups.keys()):
        subset = groups[grade]
        wins = [r for r in subset if r["_t3_return"] > 0]
        win_rate = len(wins) / len(subset) * 100
        avg_return = sum(r["_t3_return"] for r in subset) / len(subset)
        results.append({
            "grade": grade,
            "display": grade_display.get(grade, grade),
            "samples": len(subset),
            "wins": len(wins),
            "win_rate": win_rate,
            "avg_return": avg_return,
        })

    return results


def print_results(factor_results, gs_results, total_recs, with_t3):
    """Print analysis results to console."""
    print(f"\n{'='*70}")
    print(f"  FACTOR WIN RATE ANALYSIS")
    print(f"  Total records: {total_recs} | With T+3 data: {with_t3}")
    print(f"{'='*70}")

    if not factor_results:
        print("\n  [INFO] No factor fields found in rec JSON files.")
        print("  Available fields: code, name, rec_date, score")
        print("  To get factor data, rec JSON should contain fields like F1-F32, LS, KlinePattern, TrendType, GS_L2 etc.")
        return

    print(f"\n  {'Factor':<16} {'Threshold':>10} {'Samples':>8} {'Wins':>6} {'WinRate':>8} {'AvgReturn':>10}")
    print(f"  {'-'*65}")
    for r in factor_results[:50]:  # Top 50
        print(f"  {r['display']:<16} {r['threshold_label']:>10} {r['samples']:>8} {r['wins']:>6} {r['win_rate']:>7.1f}% {r['avg_return']:>+9.2f}%")

    if gs_results:
        print(f"\n  GS L2 Grade Analysis:")
        print(f"  {'Grade':<16} {'Samples':>8} {'Wins':>6} {'WinRate':>8} {'AvgReturn':>10}")
        print(f"  {'-'*55}")
        for r in gs_results:
            print(f"  {r['display']:<16} {r['samples']:>8} {r['wins']:>6} {r['win_rate']:>7.1f}% {r['avg_return']:>+9.2f}%")


def generate_html_report(factor_results, gs_results, total_recs, with_t3, files):
    """Generate styled HTML report."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = REPORT_DIR / f"factor_winrate_{timestamp}.html"

    source_list = "".join(f"<li>{f.name} ({len(json.load(open(f,'r',encoding='utf-8')))} recs)</li>" for f in files)

    # Build factor table rows
    factor_rows = ""
    for r in factor_results[:100]:
        wr_color = "#52c41a" if r["win_rate"] >= 60 else ("#faad14" if r["win_rate"] >= 40 else "#f5222d")
        ar_color = "#52c41a" if r["avg_return"] > 0 else "#f5222d"
        factor_rows += (
            f'<tr><td>{r["display"]}</td><td>{r["threshold_label"]}</td>'
            f'<td>{r["samples"]}</td><td>{r["wins"]}</td>'
            f'<td style="color:{wr_color}">{r["win_rate"]:.1f}%</td>'
            f'<td style="color:{ar_color}">{r["avg_return"]:+.2f}%</td></tr>\n'
        )

    # Build GS grade table rows
    gs_rows = ""
    if gs_results:
        for r in gs_results:
            wr_color = "#52c41a" if r["win_rate"] >= 60 else ("#faad14" if r["win_rate"] >= 40 else "#f5222d")
            ar_color = "#52c41a" if r["avg_return"] > 0 else "#f5222d"
            gs_rows += (
                f'<tr><td>{r["display"]}</td><td>{r["samples"]}</td><td>{r["wins"]}</td>'
                f'<td style="color:{wr_color}">{r["win_rate"]:.1f}%</td>'
                f'<td style="color:{ar_color}">{r["avg_return"]:+.2f}%</td></tr>\n'
            )

    gs_section = ""
    if gs_results:
        gs_section = f"""
<h2>GS L2 评级分组胜率</h2>
<table>
<thead><tr><th>评级</th><th>样本数</th><th>盈利次数</th><th>胜率</th><th>平均收益</th></tr></thead>
<tbody>{gs_rows}</tbody>
</table>
"""

    no_data_note = ""
    if not factor_results:
        no_data_note = (
            '<div class="no-data">'
            '<h3>无因子数据</h3>'
            '<p>当前 rec_*.json 文件仅包含基本字段 (code, name, rec_date, score)，不包含因子数据。</p>'
            '<p>需要包含以下字段才能进行因子分析：F1-F32, LS, KlinePattern, TrendType, GS_L2 等。</p>'
            '</div>'
        )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>因子胜率分析报告</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Microsoft YaHei', sans-serif; margin: 20px; background: #f5f5f5; }}
.container {{ max-width: 1400px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
h1 {{ color: #333; border-bottom: 2px solid #1890ff; padding-bottom: 10px; }}
h2 {{ color: #555; margin-top: 30px; border-left: 4px solid #1890ff; padding-left: 10px; }}
.meta {{ color: #888; margin-bottom: 20px; }}
.meta ul {{ margin: 5px 0; padding-left: 20px; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 15px; }}
th {{ background: #fafafa; padding: 10px 12px; text-align: left; border-bottom: 2px solid #e8e8e8; font-size: 13px; }}
td {{ padding: 8px 12px; border-bottom: 1px solid #f0f0f0; font-size: 13px; }}
tr:hover {{ background: #e6f7ff; }}
.no-data {{ background: #fff7e6; border: 1px solid #ffd591; border-radius: 6px; padding: 20px; margin: 20px 0; }}
.no-data h3 {{ color: #d46b08; margin-top: 0; }}
.no-data p {{ color: #666; margin: 5px 0; }}
.footer {{ margin-top: 30px; color: #999; font-size: 12px; text-align: center; }}
.summary {{ display: flex; gap: 15px; flex-wrap: wrap; margin: 15px 0; }}
.summary-card {{ background: #fafafa; border: 1px solid #e8e8e8; border-radius: 6px; padding: 12px 18px; min-width: 130px; }}
.summary-card .label {{ font-size: 11px; color: #888; }}
.summary-card .value {{ font-size: 20px; font-weight: bold; color: #333; margin-top: 3px; }}
</style>
</head>
<body>
<div class="container">
<h1>因子胜率分析报告</h1>
<div class="meta">
<p>生成时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
<p>数据文件:</p>
<ul>{source_list}</ul>
</div>

<div class="summary">
<div class="summary-card"><div class="label">总推荐数</div><div class="value">{total_recs}</div></div>
<div class="summary-card"><div class="label">T+3数据有效</div><div class="value">{with_t3}</div></div>
<div class="summary-card"><div class="label">因子字段数</div><div class="value">{len(set(r['factor'] for r in factor_results) if factor_results else [])}</div></div>
</div>

{no_data_note}

<h2>因子胜率排名（T+3）</h2>
<p style="color:#888">阈值: >=threshold 表示因子得分不低于该值时买入的T+3胜率。按胜率降序排列。</p>
<table>
<thead><tr><th>因子</th><th>阈值</th><th>样本数</th><th>盈利次数</th><th>胜率</th><th>平均收益</th></tr></thead>
<tbody>{factor_rows}</tbody>
</table>

{gs_section}

<div class="footer">Generated by factor_winrate.py -- Hermes/TdxClaw 因子分析系统</div>
</div>
</body>
</html>"""

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"\n  HTML report saved: {html_path}")
    return html_path


def main():
    parser = argparse.ArgumentParser(description="Factor win rate analysis from rec_*.json files")
    parser.add_argument("--html", action="store_true", help="Generate HTML report")
    args = parser.parse_args()

    all_recs, files = load_all_recs()

    conn = get_conn()
    recs_with_t3 = compute_t3_returns(all_recs, conn)
    conn.close()

    if not recs_with_t3:
        print("[ERROR] No records have valid T+3 data.", file=sys.stderr)
        sys.exit(1)

    print(f"Records with valid T+3 data: {len(recs_with_t3)}")

    # Discover factor fields
    factor_fields = discover_factor_fields(all_recs)

    # Analyze factors
    factor_results = analyze_factors(recs_with_t3, factor_fields)

    # GS L2 grade analysis
    gs_results = analyze_gs_grades(recs_with_t3)

    # Print results
    print_results(factor_results, gs_results, len(all_recs), len(recs_with_t3))

    # Generate HTML
    if args.html:
        generate_html_report(factor_results, gs_results, len(all_recs), len(recs_with_t3), files)
    else:
        print(f"\n  Tip: add --html to generate HTML report to {REPORT_DIR}/")


if __name__ == "__main__":
    main()
