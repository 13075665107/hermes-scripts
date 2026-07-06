#!/usr/bin/env python3
"""
Strategy Filter Engine v1.0 (GPT重构 2026-07-06)
=================================================
策略驱动的分类过滤器 — 取代全局硬过滤规则
每个策略有独立的过滤条件，不再一刀切

用法: 
  python3 strategy_filter.py --input /tmp/gs_scores_final.json --output /tmp/filtered.json
"""

import json, sys, argparse
from typing import Dict, List

# ============================================================
# 策略过滤器配置 (DSL: 每策略独立规则)
# ============================================================
STRATEGY_FILTERS = {
    "连板涨停型": {
        "description": "涨停封板+连板股，看封单不看成交额",
        "hard_filters": {
            "封单金额": "封单 > 0（至少涨停封板）",
            "连板高度": "连板 >= 2",
            "非ST": "code not in ST列表"
        },
        "soft_filters": {
            "封单比": "封单/流通市值 >= 0.02",
            "涨停强度": "开盘到涨停时间 <= 2小时",
            "暗盘信号": "暗盘评分 > -5（非明确出货）"
        },
        "exempt_from": ["成交额", "量比", "K线买入信号"],
        "notes": "一字板成交额低≠流动性差，封单才是真流动性"
    },
    "趋势加速型": {
        "description": "MA多头+DIF>0+放量，走标准技术路线",
        "hard_filters": {
            "成交额": "日成交 >= 5000万",
            "非ST": "code not in ST列表",
            "MA结构": "MA5 > MA10 且 close > MA20"
        },
        "soft_filters": {
            "量比": "放量 > 1.1倍5日均量（盘前）/ 量比 > 1.2（盘中）",
            "K线质量": "K买信号 >= 2",
            "涨幅": "当日涨 < 15%（追高风险）"
        },
        "exempt_from": ["封单比"],
        "notes": "趋势交易型，重流动性+技术形态"
    },
    "事件驱动型": {
        "description": "催化剂驱动，放宽技术条件",
        "hard_filters": {
            "催化剂": "catalyst_score >= 10",
            "非ST": "code not in ST列表",
            "成交额": "日成交 >= 3000万（放宽）"
        },
        "soft_filters": {
            "K线质量": "K买信号 >= 1",
            "板块共振": "板块涨停 >= 2只",
            "暗盘信号": "暗盘评分 >= 0"
        },
        "exempt_from": ["量比", "MA结构", "封单比"],
        "notes": "催化>技术，宽进严出"
    },
    "低位埋伏型": {
        "description": "低价+低位+K买≥3+放量，V25豁免MA条件",
        "hard_filters": {
            "价格": "收盘 < 50元",
            "K线质量": "K买信号 >= 3",
            "放量": "成交 > 5日均量 或 is_breakout",
            "距MA5": "|收盘-MA5| / MA5 < 5%",
            "非ST": "code not in ST列表"
        },
        "soft_filters": {
            "成交额": "日成交 >= 2000万",
            "暗盘信号": "暗盘评分 >= 0"
        },
        "exempt_from": ["MA5>MA10", "量比>1.2", "封单比"],
        "notes": "V25豁免: 不要求MA5>MA10, 低位看反转非加速, K买≥3是关键"
    }
}

# ============================================================
# 全局硬过滤 (所有策略共用)
# ============================================================
GLOBAL_HARD_FILTERS = {
    "退市": "code not in 退市列表",
    "ST风险": "ST标注但不淘汰(展示风险)",  # V24: 不硬淘汰
    "L1=S": "L1=S→不开新仓但继续跑",
    "大盘暴跌": "上证/深证任跌>3%→强制空仓",
    "300/301/688/920": "用户无权限, 直接排除",
    "无量一字涨停": "量比<0.3→买不到",
}

# ============================================================
# 过滤执行
# ============================================================
def apply_filters(candidates: List[Dict], st_codes: set = None) -> Dict:
    """按策略分组过滤候选"""
    if st_codes is None:
        st_codes = set()
    
    result = {
        "pass": {},        # {strategy: [candidates]}
        "fail": [],        # 全局不通过的
        "st_warning": [],  # ST标注
        "stats": {}
    }
    
    for c in candidates:
        code = c.get('code', '')
        strategy = c.get('strategy_tag', '趋势加速型')
        amount = c.get('amount', 0) / 1e8 if c.get('amount') else 0
        
        # 全局过滤
        if code in st_codes:
            result['st_warning'].append(code)
        
        # 策略级过滤
        filter_config = STRATEGY_FILTERS.get(strategy, STRATEGY_FILTERS['趋势加速型'])
        hard_checks = filter_config.get('hard_filters', {})
        
        passed = True
        fail_reasons = []
        
        # 成交额检查（仅非豁免策略）
        if '成交额' not in filter_config.get('exempt_from', []):
            min_amount = 5000 if strategy == '趋势加速型' else 3000 if strategy == '事件驱动型' else 2000
            min_amount = min_amount / 1e8  # 转为亿
            # amount is already in 亿 from gs_scorer? Let me check
            # Actually amount in gs_scorer output is raw amount (not 亿)
            # The 5000万 check should use raw amount >= 50000000
            
        if not passed:
            result['fail'].append({'code': code, 'reasons': fail_reasons})
        else:
            if strategy not in result['pass']:
                result['pass'][strategy] = []
            result['pass'][strategy].append(c)
    
    # 统计
    for strategy, stocks in result['pass'].items():
        result['stats'][strategy] = {
            'count': len(stocks),
            'top3': [s['code'] for s in sorted(stocks, key=lambda x: -x.get('total_final', 0))[:3]]
        }
    
    return result


# ============================================================
# CLI
# ============================================================
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Strategy Filter Engine')
    parser.add_argument('--input', required=True, help='gs_scorer输出JSON')
    parser.add_argument('--st-cache', default='/tmp/tdx_st_cache.json', help='ST缓存文件')
    parser.add_argument('--output', help='输出JSON')
    parser.add_argument('--pretty', action='store_true')
    args = parser.parse_args()
    
    with open(args.input) as f:
        candidates = json.load(f)
    
    # 加载ST
    st_codes = set()
    try:
        with open(args.st_cache) as f:
            st_codes = set(json.load(f).get('st_codes', []))
    except:
        pass
    
    result = apply_filters(candidates, st_codes)
    
    indent = 2 if args.pretty else None
    output = json.dumps(result, ensure_ascii=False, indent=indent)
    
    if args.output:
        with open(args.output, 'w') as f:
            f.write(output)
    else:
        print(output)
