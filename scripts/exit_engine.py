#!/usr/bin/env python3
"""
Exit Engine — 基于K线数据的四层退出信号计算模块

从 TDX SQLite 读取个股 K 线数据，计算退出信号并返回结构化评估。
不依赖 L2/实时数据，仅用日线 OHLCV。

输出:
  每层: { signal_level: '无信号'|'预警'|'信号'|'强制',
           details: [...] }
  综合: { exit_verdict, exit_level, exit_reason, action }
"""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = '/mnt/e/ai-shared-vault/stock-data/tdx_kline.db'
LOOKBACK = 30  # 回看天数


def _query_kline(code, market='SH', days=LOOKBACK):
    """查询个股最近N天日K线"""
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute('''
            SELECT trade_date, open, high, low, close, volume
            FROM daily_kline
            WHERE code = ? AND market = ?
            ORDER BY trade_date DESC LIMIT ?
        ''', (code, market, days)).fetchall()
        conn.close()
        
        result = []
        for r in reversed(rows):  # 从旧到新
            result.append({
                'trade_date': r[0],
                'open': r[1], 'high': r[2], 'low': r[3],
                'close': r[4], 'volume': r[5],
            })
        return result
    except Exception as e:
        print(f"  [ExitEngine] DB Error {code}: {e}")
        return []


def _ma(data, field='close', n=5):
    """计算移动平均"""
    if len(data) < n:
        return None
    vals = [d[field] for d in data[-n:]]
    return sum(vals) / n


def _volume_avg(data, n=20):
    """计算N日平均成交量"""
    vals = [d['volume'] for d in data[-n:]]
    return sum(vals) / n


def _candle_type(d):
    """判断K线类型: '阳', '阴', '十字星'"""
    body = abs(d['close'] - d['open'])
    total_range = d['high'] - d['low']
    if total_range == 0:
        return '十字星'
    if body / total_range < 0.1:
        return '十字星'
    return '阳' if d['close'] > d['open'] else '阴'


def _check_trend_weakening(data):
    """
    Layer 1: 趋势衰减识别
    输出: {'level': '无信号'|'预警'|'信号', 'details': [...]}
    """
    details = []
    if len(data) < 10:
        return {'level': '无信号', 'details': ['数据不足']}

    # 1. 涨幅斜率下降: 比较近3日和前5-8日的涨幅
    recent = data[-3:]
    earlier = data[-8:-5] if len(data) >= 8 else []
    
    if len(earlier) >= 3:
        recent_change = sum(1 for d in recent if d['close'] > d['open'])
        earlier_change = sum(1 for d in earlier if d['close'] > d['open'])
        if recent_change < earlier_change:
            details.append(f"阳线减少({earlier_change}→{recent_change})")

    # 2. 连续3日振幅收窄
    if len(data) >= 5:
        recent_amp = [round((d['high'] - d['low']) / d['close'] * 100, 2) for d in data[-3:]]
        prev_amp = [round((d['high'] - d['low']) / d['close'] * 100, 2) for d in data[-6:-3]]
        if recent_amp and prev_amp:
            avg_recent = sum(recent_amp) / len(recent_amp)
            avg_prev = sum(prev_amp) / len(prev_amp)
            if avg_recent < avg_prev * 0.7:
                details.append(f"振幅收窄({avg_prev:.1f}%→{avg_recent:.1f}%)")

    # 3. MA5斜率: 比较MA5今天和3天前的值
    if len(data) >= 10:
        close_vals = [d['close'] for d in data]
        ma5_now = sum(close_vals[-5:]) / 5
        ma5_before = sum(close_vals[-8:-3]) / 5 if len(close_vals) >= 8 else ma5_now
        if ma5_now < ma5_before:
            details.append(f"MA5下行({ma5_before:.2f}→{ma5_now:.2f})")

    # 4. 判断整体级别
    if len(details) >= 2:
        return {'level': '信号', 'details': details}
    elif len(details) >= 1:
        return {'level': '预警', 'details': details}
    return {'level': '无信号', 'details': []}


def _check_capital_exit(data):
    """
    Layer 2: 资金撤离识别
    输出: {'level': '无信号'|'信号'|'强制', 'details': [...]}
    """
    details = []
    if len(data) < 15:
        return {'level': '无信号', 'details': ['数据不足']}

    vol_avg = _volume_avg(data, 20)
    if not vol_avg or vol_avg == 0:
        return {'level': '无信号', 'details': []}

    last = data[-1]
    prev = data[-2] if len(data) >= 2 else None
    close_vals = [d['close'] for d in data]

    # 1. 放量下跌: 今日跌 + 量 > 1.5倍均量
    if prev:
        price_change = (last['close'] - prev['close']) / prev['close']
        vol_ratio = last['volume'] / vol_avg
        if price_change < -0.02 and vol_ratio > 1.5:
            details.append(f"放量下跌({vol_ratio:.1f}x均量, {price_change*100:.1f}%)")

    # 2. 上涨缩量+下跌放量 (检查最近5天)
    for i in range(max(0, len(data)-5), len(data)-1):
        d1, d2 = data[i], data[i+1]
        d1_change = (d1['close'] - d2['close']) / d2['close']  # d1比d2
        d2_vol_avg = d2['volume'] / vol_avg
        
        if d1_change > 0.02 and d2_vol_avg < 0.8:
            pass  # 上涨缩量不单独报警
        elif d1_change < -0.02 and d2_vol_avg > 1.3:
            day_str = f"[{d2['trade_date']}]"
            details.append(f"{day_str}下跌放量({d2_vol_avg:.1f}x均量)")

    # 3. MA5/MA10成交量和价格对比
    if len(data) >= 10:
        vol_5avg = sum(d['volume'] for d in data[-5:]) / 5
        vol_10avg = sum(d['volume'] for d in data[-10:]) / 10
        price_5avg = sum(d['close'] for d in data[-5:]) / 5
        price_10avg = sum(d['close'] for d in data[-10:]) / 10
        
        if vol_5avg > vol_10avg * 1.2 and price_5avg < price_10avg:
            details.append("近5日量增价跌")

    # 判断级别
    if len(details) >= 2:
        return {'level': '信号', 'details': details}
    elif len(details) >= 1:
        return {'level': '预警', 'details': details}
    return {'level': '无信号', 'details': []}


def _check_sentiment_reversal(data):
    """
    Layer 3: 情绪反转识别
    输出: {'level': '无信号'|'预警'|'信号', 'details': [...]}
    """
    details = []
    if len(data) < 5:
        return {'level': '无信号', 'details': ['数据不足']}

    vol_avg = _volume_avg(data, 20)
    if not vol_avg or vol_avg == 0:
        return {'level': '无信号', 'details': []}

    last = data[-1]
    
    # 1. 放量不涨: 今日量>1.5倍均值, 但涨幅<1%
    vol_ratio = last['volume'] / vol_avg
    prev_close = data[-2]['close'] if len(data) >= 2 else last['open']
    price_change = (last['close'] - prev_close) / prev_close
    
    if vol_ratio > 1.5 and abs(price_change) < 0.01:
        details.append(f"放量不涨({vol_ratio:.1f}x均量)")

    # 2. 长上影: 上影线 > 实体2倍
    upper_shadow = last['high'] - max(last['close'], last['open'])
    candle_body = abs(last['close'] - last['open'])
    if candle_body > 0 and upper_shadow > candle_body * 2:
        details.append(f"长上影({upper_shadow:.2f}/{candle_body:.2f})")

    # 3. 高位巨量: 量>2倍均量 但涨幅<2%
    if vol_ratio > 2.0 and price_change < 0.02:
        details.append(f"高位巨量不涨")

    # 判断级别
    if any('高位巨量' in d for d in details):
        return {'level': '信号', 'details': details}
    elif len(details) >= 1:
        return {'level': '预警', 'details': details}
    return {'level': '无信号', 'details': []}


def _check_structure_break(data):
    """
    Layer 4: 结构破坏识别
    输出: {'level': '无信号'|'预警'|'强制', 'details': [...]}
    """
    details = []
    if len(data) < 20:
        return {'level': '无信号', 'details': ['数据不足']}

    close_vals = [d['close'] for d in data]
    ma5 = sum(close_vals[-5:]) / 5
    ma10 = sum(close_vals[-10:]) / 10
    ma20 = sum(close_vals[-20:]) / 20
    last_close = data[-1]['close']

    # 1. MA5 < MA10 < MA20 (完全破坏)
    if ma5 < ma10 < ma20:
        details.append(f"MA死叉排列(MA5={ma5:.2f}<MA10={ma10:.2f}<MA20={ma20:.2f})")

    # 2. 单日跌幅 > -7%
    if len(data) >= 2:
        change = (data[-1]['close'] - data[-2]['close']) / data[-2]['close']
        if change < -0.07:
            details.append(f"单日暴跌{change*100:.1f}%")

    # 3. 跌破MA5 (首次放量)
    prev_ma5 = sum(close_vals[-6:-1]) / 5
    if last_close < ma5 and prev_ma5 >= ma5:
        details.append("首次跌破MA5")
    if last_close < ma10:
        details.append("跌破MA10")

    # 4. 极端放量阴线
    vol_avg = _volume_avg(data, 20)
    if vol_avg and vol_avg > 0:
        last = data[-1]
        vol_ratio = last['volume'] / vol_avg
        if _candle_type(last) == '阴' and vol_ratio > 2.0 and last['close'] < last['open']:
            details.append(f"极端放量阴线({vol_ratio:.1f}x均量)")

    # 判断级别
    if any('死叉' in d for d in details) or any('暴跌' in d for d in details):
        return {'level': '强制', 'details': details}
    elif any('极端' in d for d in details):
        return {'level': '信号', 'details': details}
    elif any('跌破' in d for d in details):
        return {'level': '预警', 'details': details}
    return {'level': '无信号', 'details': []}


def compute_exit(code, price=None, market='sh'):
    """
    主入口: 计算一只股票的完整退出信号

    参数:
        code: 股票代码 (如 '000001')
        price: 当前价格 (可选, 用于MA偏离度计算)
        market: 市场 'SH'/'SZ'

    返回:
        dict 包含四层评估 + 综合结论
    """
    data = _query_kline(code, market)
    if len(data) < 5:
        return {
            'symbol': f"{code}.{market}",
            'error': '数据不足',
            'layers': {},
            'verdict': '无信号',
            'level': '未知',
            'action': '无法判断'
        }

    # 四层计算
    trend = _check_trend_weakening(data)
    capital = _check_capital_exit(data)
    sentiment = _check_sentiment_reversal(data)
    structure = _check_structure_break(data)

    # 综合决策
    levels = {'强制': 4, '信号': 3, '预警': 2, '无信号': 1}
    max_level = '无信号'
    max_lv = 0
    reasons = []

    for name, layer in [('趋势衰减', trend), ('资金撤离', capital),
                         ('情绪反转', sentiment), ('结构破坏', structure)]:
        lv = levels.get(layer['level'], 0)
        if lv > max_lv:
            max_lv = lv
            max_level = layer['level']
        if layer['details']:
            reasons.append(f"{name}: {layer['level']}")

    # 决策树
    action_map = {
        '强制': '🚨 强制清仓 — 结构破坏或暴跌，无条件卖出',
        '信号': '⚠️ 减仓70% — 资金撤离或情绪反转确认',
        '预警': '⚡ 减仓30%-50% — 趋势减弱预警',
        '无信号': '✅ 持有 — 趋势正常，移动止盈',
    }
    
    # MA5移动止盈位 (如果数据够)
    trailing_stop = None
    if len(data) >= 5:
        ma5 = round(sum(d['close'] for d in data[-5:]) / 5, 2)
        trailing_stop = ma5
    elif price:
        trailing_stop = round(price * 0.95, 2)

    result = {
        'symbol': f"{code}.{market}",
        'close': data[-1]['close'] if data else price,
        'layers': {
            'trend_weakening': trend,
            'capital_exit': capital,
            'sentiment_reversal': sentiment,
            'structure_break': structure,
        },
        'verdict': action_map.get(max_level, action_map['无信号']),
        'level': max_level,
        'action': max_level,
        'trailing_stop': trailing_stop,
        'reasons': reasons,
        'data_days': len(data),
        'last_trade_date': data[-1]['trade_date'] if data else None,
    }

    return result


def compute_exit_batch(stocks, market='sh'):
    """
    批量计算多只股票的退出信号

    参数:
        stocks: list of dict, 每只需要有 'code' 字段, 可选 'market'
        market: 默认市场

    返回:
        {code: exit_result, ...}
    """
    results = {}
    for s in stocks:
        code = s.get('code', '')
        if not code:
            continue
        m = s.get('market', market)
        price = s.get('close', None)
        results[code] = compute_exit(code, price, m)
    return results


def format_exit_summary(exit_result):
    """把退出结果格式化为一行摘要文本"""
    if exit_result.get('error'):
        return ''
    
    level = exit_result.get('level', '无信号')
    reasons = exit_result.get('reasons', [])
    ts = exit_result.get('trailing_stop', None)
    
    emoji = {'强制': '🚨', '信号': '⚠️', '预警': '⚡', '无信号': '✅'}.get(level, '✅')
    
    parts = [f"{emoji} {exit_result.get('verdict', '')}"]
    if reasons:
        parts.append('; '.join(reasons))
    if ts:
        parts.append(f"移动止损: ¥{ts}")
    
    return '\n'.join(parts)


if __name__ == '__main__':
    # 测试
    import sys
    code = sys.argv[1] if len(sys.argv) > 1 else '000001'
    market = sys.argv[2] if len(sys.argv) > 2 else 'sh'
    
    result = compute_exit(code, market=market)
    print(f"\n=== Exit Engine: {code}.{market} ===")
    print(f"  Close: {result.get('close')}")
    print(f"  数据天数: {result.get('data_days')}")
    print(f"  最新交易日: {result.get('last_trade_date')}")
    print(f"  等级: {result.get('level')}")
    print(f"  移动止损: {result.get('trailing_stop')}")
    
    for name, layer in result.get('layers', {}).items():
        print(f"\n  [{name}] {layer['level']}")
        for d in layer['details']:
            print(f"    - {d}")
    
    print(f"\n  综合结论: {result.get('verdict')}")
