#!/usr/bin/env python3
"""
Strategy Drift Detector v1.0 (框架)
=====================================
漂移检测框架：对比策略近期表现 vs 历史基线，检测策略失效信号。

数据源: factorlab.db → strategy_stats 表
工作原理: 每次Pipeline生成一条strategy_stats快照，多日积累后自动生效。
         对比最近N条 vs 全部历史，计算漂移分数。

当前状态: ⏳ 数据积累中（仅1日快照，drift无意义）
         预计5~10次Pipeline运行后开始产出有效漂移信号。

用法:
  python3 strategy_drift_detector.py          # 检测所有策略漂移
  python3 strategy_drift_detector.py --status # 查看数据积累状态
  python3 strategy_drift_detector.py --raw    # 输出原始漂移数据
"""

import json
import sqlite3
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple

DB_PATH = '/mnt/e/CodeBuddywork/data/factorlab.db'

# 漂移检测参数
RECENT_WINDOW = 3       # 近期窗口：最近N次快照
BASELINE_MIN = 2        # 基线最少需要N次快照
DRIFT_THRESHOLDS = {
    'NORMAL':   0.05,   # <5% → 正常
    'WARNING':  0.15,   # 5~15% → 关注
    'DRIFT':    0.30,   # 15~30% → 明显漂移
    'BREAKDOWN': 1.00,  # >30% → 策略失效
}


# ============================================================
# 数据层
# ============================================================
def _get_strategy_snapshots() -> Dict[str, List[Dict]]:
    """按策略分组读取所有历史快照，按时间升序"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    rows = conn.execute("""
        SELECT strategy, stat_date,
               winrate_t3, avg_return_t3, std_return_t3,
               expectancy_t3, sample_count, avg_score, l2g_count
        FROM strategy_stats
        ORDER BY strategy, stat_date ASC
    """).fetchall()

    conn.close()

    grouped: Dict[str, List[Dict]] = {}
    for r in rows:
        tag = r['strategy']
        if tag not in grouped:
            grouped[tag] = []
        grouped[tag].append({
            'stat_date': r['stat_date'],
            'winrate': r['winrate_t3'] or 0,
            'avg_return': r['avg_return_t3'] or 0,
            'std_return': r['std_return_t3'] or 0,
            'expectancy': r['expectancy_t3'] or 0,
            'sample_count': r['sample_count'] or 0,
            'avg_score': r['avg_score'] or 0,
            'l2g_count': r['l2g_count'] or 0,
        })

    return grouped


# ============================================================
# 漂移计算
# ============================================================
def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def calc_drift(strategy: str, snapshots: List[Dict]) -> Optional[Dict]:
    """
    计算策略漂移分数。

    对比机制：
      - recent = 最近 N 次快照的平均值
      - baseline = 全部快照（含recent）的平均值
      - 全部快照数 < BASELINE_MIN → 数据不足

    漂移分数 (0~1)：
      winrate_drop:    recent_winrate < baseline_winrate  → 胜率下降
      return_drop:     recent_return < baseline_return    → 收益下降
      stability_decay: recent_std > baseline_std          → 波动增大

      drift_score = max(0, -winrate_drop)*0.4
                  + max(0, -return_drop)*0.3
                  + max(0, stability_change)*0.3
    """
    total = len(snapshots)

    if total < BASELINE_MIN:
        return {
            'strategy': strategy,
            'status': '数据不足',
            'drift_score': None,
            'snapshots': total,
            'required': BASELINE_MIN,
            'message': f'基线需要至少{BASELINE_MIN}次快照, 当前{total}次'
        }

    # 基线: 全部快照
    baseline_winrate = _mean([s['winrate'] for s in snapshots])
    baseline_return = _mean([s['avg_return'] for s in snapshots])
    baseline_std = _mean([s['std_return'] for s in snapshots])

    # 近期: 最近 N 次
    recent = snapshots[-RECENT_WINDOW:]
    recent_winrate = _mean([s['winrate'] for s in recent])
    recent_return = _mean([s['avg_return'] for s in recent])
    recent_std = _mean([s['std_return'] for s in recent])

    # 差值
    winrate_drop = recent_winrate - baseline_winrate
    return_drop = recent_return - baseline_return
    std_change = recent_std - baseline_std

    # 漂移分数 (仅累加负面变化)
    drift_score = (
        max(0, -winrate_drop) * 0.4
        + max(0, -return_drop) * 0.3
        + max(0, std_change) * 0.3
    )

    # 状态分类
    status = 'NORMAL'
    for s, threshold in sorted(DRIFT_THRESHOLDS.items(), key=lambda x: x[1]):
        if drift_score >= threshold:
            status = s

    return {
        'strategy': strategy,
        'status': status,
        'drift_score': round(drift_score, 4),
        'snapshots': total,
        'recent_window': RECENT_WINDOW,
        'winrate': {
            'recent': round(recent_winrate, 4),
            'baseline': round(baseline_winrate, 4),
            'drop': round(winrate_drop, 4),
        },
        'avg_return': {
            'recent': round(recent_return, 4),
            'baseline': round(baseline_return, 4),
            'drop': round(return_drop, 4),
        },
        'volatility': {
            'recent': round(recent_std, 4),
            'baseline': round(baseline_std, 4),
            'change': round(std_change, 4),
        },
    }


# ============================================================
# 输出层
# ============================================================
def _status_icon(status: str) -> str:
    return {
        'NORMAL': '✅',
        'WARNING': '⚡',
        'DRIFT': '⚠️',
        'BREAKDOWN': '🚨',
        '数据不足': '⏳',
    }.get(status, '❓')


def report_drift(results: List[Dict]) -> str:
    """生成漂移检测报告"""
    lines = []
    lines.append("=" * 60)
    lines.append("  Strategy Drift Detector")
    lines.append("=" * 60)
    lines.append(f"  生成: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"  近期窗口: 最近{RECENT_WINDOW}次快照 | 基线: ≥{BASELINE_MIN}次快照")
    lines.append("")

    # 检测结果
    lines.append(f"{'策略':<12} {'状态':<10} {'漂移分':>8} {'快照数':>6} {'胜率差':>8} {'收益差':>8} {'波动变化':>8}")
    lines.append("-" * 60)
    for r in results:
        icon = _status_icon(r['status'])
        if r['drift_score'] is not None:
            lines.append(
                f"{r['strategy']:<12} {icon}{r['status']:<8} "
                f"{r['drift_score']:>8.3f} {r['snapshots']:>6} "
                f"{r['winrate']['drop']*100:>+7.1f}% {r['avg_return']['drop']:>+7.2f}% "
                f"{r['volatility']['change']*100:>+7.1f}%"
            )
        else:
            lines.append(
                f"{r['strategy']:<12} {icon}{r['status']:<8} "
                f"{'N/A':>8} {r['snapshots']:>6} "
                f"{'—':>8} {'—':>8} {'—':>8}"
            )

    lines.append("")
    lines.append("─" * 60)
    lines.append("  状态说明:")
    lines.append("    ✅ NORMAL    — 策略表现稳定，继续持有")
    lines.append("    ⚡ WARNING   — 轻度漂移，关注后续变化")
    lines.append("    ⚠️ DRIFT     — 明显漂移，建议降权/观察")
    lines.append("    🚨 BREAKDOWN — 策略失效，建议暂停")
    lines.append("    ⏳ 数据不足   — 快照数不够基线要求，继续积累")
    lines.append("")

    # 统计
    normal = sum(1 for r in results if r['drift_score'] is not None)
    insufficient = sum(1 for r in results if r['drift_score'] is None)
    lines.append(f"  可分析: {normal}个策略 | 数据不足: {insufficient}个策略")
    lines.append("=" * 60)

    return '\n'.join(lines)


def report_status() -> str:
    """查看数据积累状态"""
    grouped = _get_strategy_snapshots()

    lines = []
    lines.append("=" * 60)
    lines.append("  漂移检测 — 数据积累状态")
    lines.append("=" * 60)
    lines.append(f"  基线要求: ≥{BASELINE_MIN}次快照/策略")
    lines.append(f"  近期窗口: {RECENT_WINDOW}次快照")
    lines.append("")

    for tag, snaps in sorted(grouped.items()):
        ready = len(snaps) >= BASELINE_MIN
        icon = '✅' if ready else '⏳'
        progress = f"{len(snaps)}/{BASELINE_MIN}"
        dates = [str(s['stat_date']) for s in snaps]
        lines.append(f"  {icon} {tag:<10} 快照: {progress}  日期: {', '.join(dates)}")

    total_snapshots = sum(len(v) for v in grouped.values())
    strategies_ready = sum(1 for v in grouped.values() if len(v) >= BASELINE_MIN)

    lines.append("")
    lines.append(f"  总快照: {total_snapshots} | "
                 f"可分析策略: {strategies_ready}/{len(grouped)} | "
                 f"需积累: {max(0, BASELINE_MIN - total_snapshots//max(len(grouped),1))}+次运行")
    lines.append("=" * 60)

    return '\n'.join(lines)


# ============================================================
# CLI
# ============================================================
def cmd_detect():
    """检测所有策略漂移"""
    grouped = _get_strategy_snapshots()
    results = []
    for tag, snaps in sorted(grouped.items()):
        result = calc_drift(tag, snaps)
        if result:
            results.append(result)
    report = report_drift(results)
    print()
    print(report)
    print()
    return results


def cmd_status():
    """查看数据积累状态"""
    report = report_status()
    print()
    print(report)
    print()


def cmd_raw():
    """输出原始漂移数据"""
    grouped = _get_strategy_snapshots()
    results = []
    for tag, snaps in sorted(grouped.items()):
        result = calc_drift(tag, snaps)
        if result:
            results.append(result)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return results


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Strategy Drift Detector')
    parser.add_argument('--status', action='store_true', help='查看数据积累状态')
    parser.add_argument('--raw', action='store_true', help='原始JSON输出')
    args = parser.parse_args()

    if args.status:
        cmd_status()
    elif args.raw:
        cmd_raw()
    else:
        cmd_detect()


if __name__ == '__main__':
    main()
