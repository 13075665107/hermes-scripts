#!/usr/bin/env python3
"""
回测报告解析器 — 从选股报告提取GS评分信号，生成回测统计

用法:
  python3 backtest_reports.py                        # 解析最新报告
  python3 backtest_reports.py --dir <目录>           # 批量解析目录下所有报告
  python3 backtest_reports.py --output <输出.md>     # 指定输出文件

数据流:
  选股报告(MD) → GS L1/L2解析 → K线信号提取 → 入场/出场 → 回测统计
"""

import sys
import re
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta

# 配置
REPORT_DIR = Path("/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告")
DB_PATH = "/mnt/e/ai-shared-vault/stock-data/tdx_kline.db"
DEFAULT_OUTPUT = Path("/mnt/e/CodeBuddywork/reports/回测报告.md")


def parse_gs_signal(text):
    """从文本中提取GS L1/L2评分"""
    signals = []
    
    # GS L1: G(优秀)/S(一般)/N(不合格)
    l1_match = re.search(r"GS L1\s*[=：:]\s*([GSN])", text)
    l1 = l1_match.group(1) if l1_match else None
    
    # GS L2: 综合评分
    l2_match = re.search(r"GS L2\s*[=：:]\s*(\d+)", text)
    l2 = int(l2_match.group(1)) if l2_match else 0
    
    # K线形态信号
    kline_patterns = re.findall(r"(多方炮|早晨之星|曙光初现|红三兵|上升三法|蛟龙出海|"
                                r"黄昏之星|乌云盖顶|三只乌鸦|下降三法|断头铡刀)", text)
    
    # 入场/出场
    entry_prices = re.findall(r"入场[价位]?\s*[：:]\s*(\d+\.?\d*)", text)
    exit_prices = re.findall(r"出场[价位]?\s*[：:]\s*(\d+\.?\d*)", text)
    
    # 止损
    stop_loss = re.findall(r"止损[价位]?\s*[：:]\s*(\d+\.?\d*)", text)
    
    return {
        "gs_l1": l1,
        "gs_l2": l2,
        "kline_patterns": kline_patterns,
        "entry_price": float(entry_prices[0]) if entry_prices else None,
        "exit_price": float(exit_prices[0]) if exit_prices else None,
        "stop_loss": float(stop_loss[0]) if stop_loss else None,
    }


def parse_report_file(filepath):
    """解析单个选股报告，提取所有推荐标的的GS信号"""
    if not filepath.exists():
        return []
    
    content = filepath.read_text(encoding="utf-8")
    
    # 提取日期
    date_match = re.search(r"(\d{8})", str(filepath.name))
    report_date = date_match.group(1) if date_match else "unknown"
    
    # 按股票分割
    results = []
    
    # 查找所有股票代码 (6位数字，6xx/0xx/3xx开头)
    stock_blocks = re.finditer(r"(\d{6})\s", content)
    
    seen_codes = set()
    for match in stock_blocks:
        code = match.group(1)
        if code in seen_codes:
            continue
        seen_codes.add(code)
        
        # 取该代码周围的上下文 (前后各500字)
        start = max(0, match.start() - 100)
        end = min(len(content), match.end() + 1000)
        context = content[start:end]
        
        signal = parse_gs_signal(context)
        signal["code"] = code
        signal["report_date"] = report_date
        
        results.append(signal)
    
    return results


def calculate_winrate(signals, horizon_days=1):
    """计算指定持有期的胜率"""
    if not signals:
        return {"winrate": 0, "total": 0, "wins": 0, "losses": 0}
    
    conn = sqlite3.connect(DB_PATH)
    
    wins = 0
    losses = 0
    total = 0
    
    for sig in signals:
        if not sig.get("entry_price") or not sig.get("report_date"):
            continue
        
        report_date = sig["report_date"]
        entry_date = report_date  # 报告日期 = 下个交易日入场
        
        # 查询 T+N 日的收盘价
        row = conn.execute(
            "SELECT trade_date, close FROM daily_kline "
            "WHERE code=? AND trade_date>=? "
            "ORDER BY trade_date ASC LIMIT ?",
            (sig["code"], report_date, horizon_days + 1)
        ).fetchall()
        
        if len(row) < 2:
            continue
        
        entry_close = sig["entry_price"]
        exit_close = row[-1][1]  # T+N 日收盘价
        
        total += 1
        if exit_close > entry_close:
            wins += 1
        else:
            losses += 1
    
    conn.close()
    
    return {
        "winrate": wins / total * 100 if total > 0 else 0,
        "total": total,
        "wins": wins,
        "losses": losses,
    }


def generate_report(signals, output_path):
    """生成回测统计报告"""
    # 按GS等级分组
    g_signals = [s for s in signals if s.get("gs_l1") == "G"]
    s_signals = [s for s in signals if s.get("gs_l1") == "S"]
    n_signals = [s for s in signals if s.get("gs_l1") == "N"]
    
    # 各horizon胜率
    t1 = calculate_winrate(signals, 1)
    t3 = calculate_winrate(signals, 3)
    t5 = calculate_winrate(signals, 5)
    
    t1_g = calculate_winrate(g_signals, 1)
    t3_g = calculate_winrate(g_signals, 3)
    
    lines = [
        f"# 回测报告",
        f"",
        f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"分析信号数: {len(signals)}",
        f"",
        f"## 整体胜率",
        f"",
        f"| Horizon | 胜率 | 胜/负/总 |",
        f"|---------|------|----------|",
        f"| T+1 | {t1['winrate']:.1f}% | {t1['wins']}/{t1['losses']}/{t1['total']} |",
        f"| T+3 | {t3['winrate']:.1f}% | {t3['wins']}/{t3['losses']}/{t3['total']} |",
        f"| T+5 | {t5['winrate']:.1f}% | {t5['wins']}/{t5['losses']}/{t5['total']} |",
        f"",
        f"## GS L1 分级胜率",
        f"",
        f"| GS等级 | 数量 | T+1胜率 | T+3胜率 |",
        f"|--------|------|---------|---------|",
        f"| G (优秀) | {len(g_signals)} | {t1_g['winrate']:.1f}% | {t3_g['winrate']:.1f}% |",
        f"| S (一般) | {len(s_signals)} | - | - |",
        f"| N (不合格) | {len(n_signals)} | - | - |",
        f"",
        f"## K线形态统计",
    ]
    
    # 形态统计
    pattern_count = {}
    for sig in signals:
        for pat in sig.get("kline_patterns", []):
            pattern_count[pat] = pattern_count.get(pat, 0) + 1
    
    if pattern_count:
        lines += [
            f"| 形态 | 出现次数 |",
            f"|------|----------|",
        ]
        for pat, cnt in sorted(pattern_count.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"| {pat} | {cnt} |")
    
    lines += [
        f"",
        f"## GS L1 信号明细",
    ]
    
    for sig in sorted(signals, key=lambda x: x.get("gs_l2", 0), reverse=True):
        lines.append(
            f"### {sig['code']} — GS L1:{sig.get('gs_l1','?')} L2:{sig.get('gs_l2',0)}"
        )
        if sig.get("entry_price"):
            lines.append(f"- 入场价: {sig['entry_price']}")
        if sig.get("stop_loss"):
            lines.append(f"- 止损价: {sig['stop_loss']}")
        if sig.get("kline_patterns"):
            lines.append(f"- 形态: {', '.join(sig['kline_patterns'])}")
        lines.append(f"- 日期: {sig.get('report_date', '?')}")
        lines.append("")
    
    # 保存
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[报告] 已保存: {output_path}")
    
    return str(output_path)


def main():
    output_path = DEFAULT_OUTPUT
    report_dir = REPORT_DIR
    
    # 参数解析
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--dir" and i + 1 < len(args):
            report_dir = Path(args[i + 1])
            i += 2
        elif args[i] == "--output" and i + 1 < len(args):
            output_path = Path(args[i + 1])
            i += 2
        else:
            i += 1
    
    if not report_dir.exists():
        print(f"[error] 报告目录不存在: {report_dir}")
        sys.exit(1)
    
    # 收集报告文件
    report_files = sorted(report_dir.glob("选股报告_*.md"), reverse=True)
    
    if not report_files:
        print(f"[error] 没有找到选股报告文件")
        sys.exit(1)
    
    # 默认只分析最新3天
    recent_files = report_files[:3] if "--dir" not in sys.argv else report_files
    
    print(f"[解析] 共 {len(recent_files)} 个报告文件")
    
    all_signals = []
    for f in recent_files:
        signals = parse_report_file(f)
        print(f"  {f.name}: {len(signals)} 条信号")
        all_signals.extend(signals)
    
    if all_signals:
        report_file = generate_report(all_signals, output_path)
        print(f"\n[完成] {len(all_signals)} 条信号 → {report_file}")
    else:
        print("[warn] 未提取到有效信号")


if __name__ == '__main__':
    main()
