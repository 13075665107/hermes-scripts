#!/usr/bin/env python3
"""
美股隔夜数据采集 — 获取最新美股收盘数据，判断隔夜方向

用法:
  python3 scripts/us_overnight.py           # 纯文本输出
  python3 scripts/us_overnight.py --json    # JSON格式输出

数据源: 新浪财经API (免费)
覆盖: 3大指数 + 22个行业ETF
"""

import sys
import json
import urllib.request
from datetime import datetime


# 美股三大指数 (新浪代码)
US_INDICES = {
    "道琼斯": "int_dji",
    "纳斯达克": "int_nasdaq", 
    "标普500": "int_sp500",
}

# 美股行业ETF (23个主要板块)
SECTOR_ETFS = {
    "XLE": "能源",
    "XLF": "金融",
    "XLK": "科技",
    "XLI": "工业",
    "XLB": "材料",
    "XLY": "可选消费",
    "XLP": "必选消费",
    "XLV": "医疗保健",
    "XLU": "公用事业",
    "XLRE": "房地产",
    "XLC": "通信服务",
    "SMH": "半导体",
    "QQQ": "纳斯达克100",
    "IWM": "罗素2000",
    "DIA": "道指ETF",
    "SPY": "标普ETF",
    "EEM": "新兴市场",
    "EFA": "发达市场",
    "TLT": "20年国债",
    "GLD": "黄金",
    "USO": "原油",
    "UUP": "美元",
    "VIX": "恐慌指数",
}

# 新浪API URL模板
SINA_API = "https://hq.sinajs.cn/list={}"


def fetch_sina_price(symbols):
    """从新浪API获取美股价格"""
    url = SINA_API.format(",".join(symbols))
    req = urllib.request.Request(url, headers={
        "Referer": "https://finance.sina.com.cn",
        "User-Agent": "Mozilla/5.0",
    })
    
    results = {}
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read().decode("gbk")
            lines = data.strip().split("\n")
            for line in lines:
                if "=" not in line:
                    continue
                parts = line.split('="')
                if len(parts) < 2:
                    continue
                symbol = parts[0].split("_")[-1].split(".")[0]
                values = parts[1].strip('";').split(",")
                if len(values) >= 3:
                    try:
                        price = float(values[1])  # 最新价
                        change = float(values[2])  # 涨跌额
                        change_pct = float(values[3]) if len(values) > 3 else 0  # 涨跌幅
                        name = values[0]
                        results[symbol] = {
                            "name": name,
                            "price": price,
                            "change": change,
                            "change_pct": change_pct,
                        }
                    except (ValueError, IndexError):
                        continue
    except Exception as e:
        print(f"[warn] 新浪API获取失败: {e}", file=sys.stderr)
    
    return results


def build_sina_codes():
    """构建新浪美股代码列表"""
    codes = []
    code_map = {}
    
    for name, sina_code in US_INDICES.items():
        full_code = f"gb_{sina_code}"
        codes.append(full_code)
        code_map[full_code] = name
    
    for etf, name in SECTOR_ETFS.items():
        full_code = f"gb_{etf.lower()}"
        codes.append(full_code)
        code_map[full_code] = name
    
    return codes, code_map


def determine_orientation(indices, etfs):
    """判断隔夜方向"""
    if not indices:
        return "unknown", 0
    
    # 计算加权涨跌
    weights = {"道琼斯": 0.25, "纳斯达克": 0.35, "标普500": 0.4}
    weighted_change = 0
    
    for name, weight in weights.items():
        if name in indices:
            weighted_change += indices[name]["change_pct"] * weight
    
    # 方向判定
    if weighted_change > 0.5:
        direction = "bullish"
    elif weighted_change < -0.5:
        direction = "bearish"
    else:
        direction = "neutral"
    
    # 计算ETF涨跌比
    up_count = sum(1 for e in etfs.values() if e["change_pct"] > 0)
    down_count = sum(1 for e in etfs.values() if e["change_pct"] < 0)
    
    return direction, weighted_change, up_count, down_count


def main():
    codes, code_map = build_sina_codes()
    results = fetch_sina_price(codes)
    
    # 分类结果
    indices = {}
    etfs = {}
    
    for code, name in code_map.items():
        if code not in results:
            continue
        data = results[code]
        if name in US_INDICES.values():
            indices[name] = data
        else:
            etfs[name] = data
    
    # 方向判断
    direction, weighted_change, up_count, down_count = determine_orientation(indices, etfs)
    
    # 方向中文
    direction_cn = {"bullish": "多头", "bearish": "空头", "neutral": "中性", "unknown": "未知"}
    
    if "--json" in sys.argv:
        output = {
            "timestamp": datetime.now().isoformat(),
            "orientation": direction,
            "orientation_cn": direction_cn.get(direction, "未知"),
            "weighted_change": round(weighted_change, 2),
            "indices": indices,
            "sector_etfs": etfs,
            "closes": {n: d["price"] for n, d in indices.items()},
            "uptick_ratio": f"{up_count}/{up_count + down_count}" if up_count + down_count > 0 else "0/0",
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"=== 美股隔夜数据 ({datetime.now().strftime('%Y-%m-%d')}) ===")
        print(f"方向判定: {direction_cn.get(direction, '未知')} ({weighted_change:+.2f}%)")
        print()
        print("三大指数:")
        for name, data in indices.items():
            print(f"  {name}: {data['price']:.2f} ({data['change_pct']:+.2f}%)")
        print()
        print(f"行业ETF 涨跌比: {up_count}:{down_count}")
        print()
        print("主要ETF:")
        for name, data in sorted(etfs.items(), key=lambda x: abs(x[1]["change_pct"]), reverse=True)[:8]:
            print(f"  {name} ({SECTOR_ETFS.get(name, '')}): {data['price']:.2f} ({data['change_pct']:+.2f}%)")


if __name__ == '__main__':
    main()
