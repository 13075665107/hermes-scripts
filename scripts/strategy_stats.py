#!/usr/bin/env python3
"""
Strategy Statistics Intelligence System v6.7
=============================================
三维透视聚合: 策略维度 × 结果维度 × 风险维度(exit_engine)

架构: 纯SQLite视图 + 轻量Python输出层
数据源: factorlab.db → vw_strategy_stats / vw_strategy_l2 / vw_exit_accuracy

用法:
  python3 strategy_stats.py                    # 完整智能报告
  python3 strategy_stats.py --ssi              # 只���示SSI稳定性指数
  python3 strategy_stats.py --raw              # 原始视图数据(JSON)
"""

import json
import sys
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple

DB_PATH = '/mnt/e/CodeBuddywork/data/factorlab.db'


# ============================================================
# 查询层
# ============================================================
def _query(sql: str, params: tuple = ()) -> List[Dict]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def _query_one(sql: str, params: tuple = ()) -> Dict:
    rows = _query(sql, params)
    return rows[0] if rows else {}


# ============================================================
# 策略报告 (从视图读取)
# ============================================================
def report_from_views() -> str:
    """从三个视图组装策略智能报告"""
    stats = _query("SELECT * FROM vw_strategy_stats ORDER BY expectancy_t3 DESC")
    l2 = _query("SELECT * FROM vw_strategy_l2 ORDER BY strategy_tag, l2_grade")
    exit_acc = _query("SELECT * FROM vw_exit_accuracy ORDER BY force_hit_bad_rate DESC")

    lines = []
    lines.append("=" * 60)
    lines.append("  Strategy Intelligence Report")
    lines.append("=" * 60)
    lines.append(f"  生成: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    total = sum(s['sample_size'] for s in stats)
    lines.append(f"  数据: rec_history ({total}条)")
    lines.append("")

    # —— [1] 策略收益排名 ——
    lines.append("─" * 60)
    lines.append("  【1. 策略收益排名】")
    lines.append("─" * 60)
    header = f"{'策略':<12} {'样本':>5} {'T+3均值':>8} {'胜率':>7} {'期望':>8} {'强制退出':>8} {'L2-G比':>6}"
    lines.append(header)
    lines.append("-" * 60)
    for s in stats:
        lines.append(
            f"{s['strategy_tag']:<12} {s['sample_size']:>5} "
            f"{s['avg_return_t3']:>+7.2f}% {s['winrate_t3']*100:>6.1f}% "
            f"{s['expectancy_t3']:>+7.2f}% {s['forced_exit_rate']*100:>7.1f}% "
            f"{s['l2g_ratio']:>5.1%}"
        )

    # —— [2] 风险结构 ——
    lines.append("")
    lines.append("─" * 60)
    lines.append("  【2. 风险结构 (exit_engine × 策略)】")
    lines.append("─" * 60)
    for s in stats:
        tag = s['strategy_tag']
        forced = s['forced_exit_rate'] * 100
        warning = s['warning_rate'] * 100
        safe = s['safe_rate'] * 100
        lines.append(f"  {tag:<10} 强制{forced:>5.1f}%  预警{warning:>5.1f}%  安全{safe:>5.1f}%")
    lines.append("")

    # —— [3] exit_engine 有效性 ——
    lines.append("─" * 60)
    lines.append("  【3. exit_engine 有效性验证】")
    lines.append("─" * 60)
    for e in exit_acc:
        tag = e['strategy_tag']
        lines.append(f"  {tag:<10}")
        lines.append(f"    强制命中回撤: {e['force_hit_bad_rate']*100:>5.1f}%"
                     f"    预警命中回撤: {e['warn_hit_bad_rate']*100:>5.1f}%"
                     f"    漏报率: {e['miss_rate']*100:>5.1f}%")

    # —— [4] 策略 × L2 联合透视 ——
    lines.append("")
    lines.append("─" * 60)
    lines.append("  【4. 策略 × L2 联合透视】")
    lines.append("─" * 60)
    header_l2 = f"{'策略':<12} {'L2':<6} {'样本':>5} {'T+3':>7} {'胜率':>7} {'强制率':>7}"
    lines.append(header_l2)
    lines.append("-" * 60)
    for r in l2:
        lines.append(
            f"{r['strategy_tag']:<12} {r['l2_grade']:<6} {r['n']:>5} "
            f"{r['avg_t3']:>+6.2f}% {r['winrate']*100:>6.1f}% "
            f"{r['forced_rate']*100:>6.1f}%"
        )

    # —— [5] 关键结论 ——
    lines.append("")
    lines.append("─" * 60)
    lines.append("  【5. 关键结论】")
    lines.append("─" * 60)

    if stats:
        best = stats[0]
        lines.append(f"  ✔ 赚钱核心: {best['strategy_tag']} "
                     f"(T+3 {best['avg_return_t3']:+.1f}% / 胜率 {best['winrate_t3']*100:.1f}%)")

        worst = stats[-1]
        if worst['expectancy_t3'] < 0:
            lines.append(f"  ✘ 风险来源: {worst['strategy_tag']} "
                         f"(期望 {worst['expectancy_t3']:.2f}% / 强制退出 {worst['forced_exit_rate']*100:.1f}%)")

        # exit_engine 整体效能
        avg_force_hit = sum(e['force_hit_bad_rate'] for e in exit_acc) / len(exit_acc) if exit_acc else 0
        avg_miss = sum(e['miss_rate'] for e in exit_acc) / len(exit_acc) if exit_acc else 0
        lines.append(f"  📊 exit_engine 强制信号准确率: {avg_force_hit*100:.1f}%")
        lines.append(f"  📊 exit_engine 漏报率(无信号却亏损): {avg_miss*100:.1f}%")

    lines.append("")
    lines.append("=" * 60)

    return '\n'.join(lines)


# ============================================================
# SSI — 策略稳定性指数
# ============================================================
def calc_ssi() -> List[Dict]:
    """计算四维SSI: 收益稳定性×市场适应性×风险一致性×退出可控性

    公式:
      RS = 1 - std(return_t3) / (abs(mean(return_t3)) + ε)
      RC = 1 - std(forced_exit_rate_across_l2_grades)
      EC = 1 - mean(forced_exit_rate)
      SSI = 0.35 * RS + 0.25 * RS_dummy + 0.20 * RC + 0.20 * EC

    注意: 由于当前只有1天数据, MA(市场适应性)无法直接计算(缺sentiment_stage),
          暂用收益稳定性权重加倍替代, 等数据积累后补充。
    """
    stats = _query("SELECT * FROM vw_strategy_stats")
    l2 = _query("SELECT * FROM vw_strategy_l2")

    results = []
    for s in stats:
        tag = s['strategy_tag']

        # 1. 收益稳定性 RS
        returns = _query(
            "SELECT return_t3 FROM rec_history WHERE strategy_tag = ? AND return_t3 IS NOT NULL",
            (tag,)
        )
        vals = [r['return_t3'] for r in returns]
        n = len(vals)
        if n == 0:
            continue
        mean_r = sum(vals) / n
        std_r = (sum((v - mean_r) ** 2 for v in vals) / n) ** 0.5
        eps = 1e-6
        rs = 1 - std_r / (abs(mean_r) + eps)

        # 2. 风险一致性 RC (各L2等级的强制退出率标准差)
        l2_forced = [r['forced_rate'] for r in l2 if r['strategy_tag'] == tag]
        if len(l2_forced) > 1:
            mean_f = sum(l2_forced) / len(l2_forced)
            std_f = (sum((f - mean_f) ** 2 for f in l2_forced) / len(l2_forced)) ** 0.5
            rc = 1 - std_f
        else:
            rc = 0.5  # 单等级无法计算一致性

        # 3. 退出可控性 EC
        ec = 1 - s['forced_exit_rate']

        # 4. 综合 SSI
        # 缺少MA维度, 暂时: RS权重0.35→0.50, RC保持0.20, EC保持0.20, 留0.10给未来MA
        ssi = 0.50 * rs + 0.20 * rc + 0.20 * ec + 0.10 * 0.5

        results.append({
            'strategy': tag,
            'SSI': round(ssi, 4),
            'RS': round(rs, 4),
            'RC': round(rc, 4),
            'EC': round(ec, 4),
            'sample': n,
        })

    results.sort(key=lambda x: -x['SSI'])
    return results


def report_ssi() -> str:
    """生成SSI报告"""
    ssi_data = calc_ssi()
    if not ssi_data:
        return ""

    lines = []
    lines.append("=" * 60)
    lines.append("  Strategy Stability Index (SSI)")
    lines.append("=" * 60)
    lines.append(f"  生成: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"  ⚠ 当前仅单日数据, SSI为初步估算")
    lines.append("")
    lines.append(f"{'策略':<12} {'SSI':>6} {'RS(收益稳):>10'} {'RC(风险一致):>12'} {'EC(退出可控):>12'} {'样本':>5}")
    lines.append("-" * 60)
    for r in ssi_data:
        lines.append(f"{r['strategy']:<12} {r['SSI']:>6.3f}  {r['RS']:>8.4f}         {r['RC']:>8.4f}          {r['EC']:>8.4f}  {r['sample']:>5}")
    lines.append("")

    if ssi_data:
        best = ssi_data[0]
        worst = ssi_data[-1]
        lines.append(f"  🏆 最稳定: {best['strategy']} (SSI={best['SSI']:.3f})")
        lines.append(f"  ⚠  最波动: {worst['strategy']} (SSI={worst['SSI']:.3f})")
        lines.append("")

        # 解读
        stable = [r for r in ssi_data if r['SSI'] >= 0.6]
        unstable = [r for r in ssi_data if r['SSI'] < 0.4]
        if stable:
            for s in stable:
                lines.append(f"  ✅ {s['strategy']}: SSI ≥ 0.6 → 策略结构稳定, 可做核心仓位")
        if unstable:
            for s in unstable:
                lines.append(f"  ⚠️ {s['strategy']}: SSI < 0.4 → 策略波动大, 需控制仓位")
        lines.append("")
        lines.append("  📌 说明: SSI综合4个维度(RS收益稳定性/RC风险一致性/EC退出可控性)")
        lines.append("        MA(市场适应性)待数据积累后补充, 当前权重临时分配")

    lines.append("")
    lines.append("=" * 60)
    return '\n'.join(lines)


# ============================================================
# CLI
# ============================================================
def cmd_stats():
    print("🔄 [Strategy Stats] 从视图加载策略统计...")
    report = report_from_views()
    print()
    print(report)
    print()
    return report


def cmd_ssi():
    print("🔄 [SSI] 计算策略稳定性指数...")
    report = report_ssi()
    print()
    print(report)
    print()
    return report


def cmd_full():
    report1 = report_from_views()
    report2 = report_ssi()
    combined = report1 + '\n' + report2
    print(combined)
    return combined


def cmd_raw():
    data = {
        'vw_strategy_stats': _query("SELECT * FROM vw_strategy_stats ORDER BY expectancy_t3 DESC"),
        'vw_strategy_l2': _query("SELECT * FROM vw_strategy_l2 ORDER BY strategy_tag, l2_grade"),
        'vw_exit_accuracy': _query("SELECT * FROM vw_exit_accuracy ORDER BY force_hit_bad_rate DESC"),
        'ssi': calc_ssi(),
    }
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return data


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Strategy Statistics Intelligence')
    parser.add_argument('--ssi', action='store_true', help='只显示SSI稳定性指数')
    parser.add_argument('--full', action='store_true', help='完整报告(策略+SSI)')
    parser.add_argument('--raw', action='store_true', help='原始JSON')
    args = parser.parse_args()

    if args.ssi:
        cmd_ssi()
    elif args.raw:
        cmd_raw()
    elif args.full:
        cmd_full()
    else:
        cmd_stats()


if __name__ == '__main__':
    main()
