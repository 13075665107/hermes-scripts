#!/usr/bin/env python3
"""
全量股票分析 V6 — 批量分析股票的技术面、基本面、资金面

用法:
  python3 stock_analysis_full.py                  # 分析全部候选
  python3 stock_analysis_full.py 000001 600036    # 分析指定股票
  python3 stock_analysis_full.py --report         # 生成分析报告

数据源: TDX K线 + 实时行情桥 + neodata
"""

import sys
import json
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

# 配置
DB_PATH = "/mnt/e/ai-shared-vault/stock-data/tdx_kline.db"
REPORT_PATH = Path("/mnt/e/CodeBuddywork/reports")
BRIDGE_SCRIPT = "/mnt/e/wsl-data/hermes/local/bin/tdx_bridge.py"
KLINE_SCRIPT = "/mnt/e/wsl-data/hermes/local/bin/kline_pattern.py"


def get_stock_list(codes=None):
    """获取股票列表"""
    if codes:
        return codes
    
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT code FROM stocks WHERE name IS NOT NULL ORDER BY code LIMIT 100"
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


def get_kline_data(code, days=60):
    """获取K线数据"""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT trade_date, open, high, low, close, volume FROM daily_kline "
        "WHERE code=? ORDER BY trade_date DESC LIMIT ?",
        (code, days)
    ).fetchall()
    conn.close()
    return list(reversed([dict(zip(['date','open','high','low','close','vol'], r)) for r in rows]))


def analyze_kline(code, kline):
    """K线分析 — 趋势/形态/量价"""
    if len(kline) < 20:
        return {"status": "insufficient_data", "count": len(kline)}
    
    closes = [k['close'] for k in kline]
    volumes = [k['vol'] for k in kline]
    latest = kline[-1]
    
    # 均线
    ma5 = sum(closes[-5:]) / 5 if len(closes) >= 5 else closes[-1]
    ma10 = sum(closes[-10:]) / 10 if len(closes) >= 10 else closes[-1]
    ma20 = sum(closes[-20:]) / 20 if len(closes) >= 20 else closes[-1]
    
    # 趋势判定
    trend = "up" if ma5 > ma10 > ma20 else "down" if ma5 < ma10 < ma20 else "sideways"
    
    # 量比
    avg_vol5 = sum(volumes[-5:]) / 5
    avg_vol20 = sum(volumes[-20:]) / 20
    vol_ratio = avg_vol5 / avg_vol20 if avg_vol20 > 0 else 1
    
    # 涨跌幅
    if len(kline) >= 2:
        chg = (closes[-1] - closes[-2]) / closes[-2] * 100
    else:
        chg = 0
    
    return {
        "code": code,
        "price": latest['close'],
        "date": latest['date'],
        "ma5": round(ma5, 2),
        "ma10": round(ma10, 2),
        "ma20": round(ma20, 2),
        "trend": trend,
        "change_pct": round(chg, 2),
        "vol_ratio": round(vol_ratio, 2),
        "kline_count": len(kline),
    }


def get_kline_pattern(code):
    """获取K线形态"""
    try:
        r = subprocess.run(
            ["python3", KLINE_SCRIPT, code, "30"],
            capture_output=True, text=True, timeout=15
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return "未知"


def analyze_stock(code):
    """单只股票完整分析"""
    kline = get_kline_data(code)
    analysis = analyze_kline(code, kline)
    
    if analysis.get("status") == "insufficient_data":
        analysis["code"] = code
        return analysis
    
    # K线形态
    analysis["pattern"] = get_kline_pattern(code)
    
    # 简单评分
    score = 0
    details = []
    
    # 趋势评分 (0-30)
    if analysis["trend"] == "up":
        score += 30
        details.append("趋势向上 +30")
    elif analysis["trend"] == "sideways":
        score += 15
        details.append("趋势横盘 +15")
    
    # 量价评分 (0-25)
    if analysis["vol_ratio"] > 1.2:
        score += 25
        details.append(f"放量{analysis['vol_ratio']:.1f}x +25")
    elif analysis["vol_ratio"] > 0.8:
        score += 15
        details.append("量能正常 +15")
    
    # 位置评分 (0-25)
    price_vs_ma20 = (analysis["price"] - analysis["ma20"]) / analysis["ma20"] * 100
    if -2 < price_vs_ma20 < 2:
        score += 25
        details.append("价格接近20日均线 +25")
    elif price_vs_ma20 < -5:
        score += 15
        details.append("超跌 +15")
    elif price_vs_ma20 > 10:
        score += 5
        details.append("高位 +5")
    else:
        score += 15
        details.append("正常位置 +15")
    
    # 形态加分 (0-20)
    pattern_scores = {
        "多方炮": 20, "早晨之星": 18, "曙光初现": 15,
        "红三兵": 15, "上升三法": 18, "蛟龙出海": 20,
    }
    for pat, ps in pattern_scores.items():
        if pat in analysis.get("pattern", ""):
            score += ps
            details.append(f"{pat} +{ps}")
            break
    
    analysis["score"] = score
    analysis["score_details"] = details
    analysis["grade"] = "A" if score >= 75 else "B" if score >= 55 else "C" if score >= 35 else "D"
    
    return analysis


def build_report(results):
    """生成分析报告"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 排序
    sorted_results = sorted([r for r in results if r.get("score")], 
                           key=lambda x: x["score"], reverse=True)
    
    # 统计
    grades = {"A": 0, "B": 0, "C": 0, "D": 0}
    for r in sorted_results:
        grades[r.get("grade", "D")] = grades.get(r.get("grade", "D"), 0) + 1
    
    # 生成报告
    lines = [
        f"# 全量股票分析报告 V6",
        f"",
        f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"分析数量: {len(sorted_results)} 只",
        f"",
        f"## 评分分布",
        f"| 等级 | 数量 | 占比 |",
        f"|------|------|------|",
    ]
    for g in ["A", "B", "C", "D"]:
        cnt = grades.get(g, 0)
        pct = cnt / len(sorted_results) * 100 if sorted_results else 0
        lines.append(f"| {g} | {cnt} | {pct:.1f}% |")
    
    lines += [
        f"",
        f"## Top A级股票",
        f"| 代码 | 名称 | 收盘价 | 趋势 | 量比 | 涨幅% | 评分 | 形态 |",
        f"|------|------|--------|------|------|-------|------|------|",
    ]
    
    for r in sorted_results:
        if r.get("grade") != "A":
            continue
        lines.append(
            f"| {r['code']} | - | {r['price']:.2f} | "
            f"{r['trend']} | {r['vol_ratio']:.1f} | "
            f"{r['change_pct']:+.1f} | {r['score']} | "
            f"{r.get('pattern','-')[:15]} |"
        )
    
    # K线形态详细
    lines += [
        f"",
        f"## K线形态详情",
    ]
    for r in sorted_results[:20]:
        if r.get("pattern"):
            lines.append(f"### {r['code']}")
            lines.append(f"- 价格: {r['price']:.2f}")
            lines.append(f"- 评分: {r['score']} ({r.get('grade', '-')})")
            lines.append(f"- 形态: {r['pattern']}")
            lines.append(f"- 评分依据: {'; '.join(r.get('score_details', []))}")
            lines.append("")
    
    # 评分详情
    lines += [
        f"",
        f"## 完整评分详情",
    ]
    for r in sorted_results[:30]:
        lines.append(
            f"### {r['code']} — 评分{r['score']} ({r.get('grade','-')})"
        )
        for detail in r.get("score_details", []):
            lines.append(f"- {detail}")
        lines.append("")
    
    report_text = "\n".join(lines)
    
    # 保存
    REPORT_PATH.mkdir(parents=True, exist_ok=True)
    report_file = REPORT_PATH / f"stock_analysis_{timestamp}.md"
    report_file.write_text(report_text, encoding="utf-8")
    
    print(f"[报告] 已保存到: {report_file}")
    return report_text


def main():
    codes = None
    generate_report = "--report" in sys.argv
    
    # 过滤标志参数
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        codes = args
    
    print(f"[分析] 全量股票分析 V6")
    print(f"[分析] 待分析: {'指定' if codes else '全部候选'}")
    
    stock_list = get_stock_list(codes)
    print(f"[分析] 共 {len(stock_list)} 只")
    
    results = []
    for i, code in enumerate(stock_list):
        if i % 10 == 0:
            print(f"[进度] {i+1}/{len(stock_list)}")
        try:
            result = analyze_stock(code)
            results.append(result)
        except Exception as e:
            results.append({"code": code, "error": str(e)})
    
    # 打印摘要
    scored = [r for r in results if r.get("score")]
    a_count = sum(1 for r in scored if r.get("grade") == "A")
    print(f"\n[完成] A级: {a_count} / 总数: {len(scored)}")
    
    if generate_report:
        report = build_report(results)
        print(report[:200])
    
    # 保存JSON
    json_path = Path("/mnt/e/CodeBuddywork/data") / f"stock_analysis_{datetime.now().strftime('%Y%m%d')}.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[JSON] 已保存: {json_path}")


if __name__ == '__main__':
    main()
