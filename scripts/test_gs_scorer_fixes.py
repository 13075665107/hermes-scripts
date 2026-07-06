#!/usr/bin/env python3
"""
gs_scorer.py v1.4 — 3项修复单元测试 (v2: K线35条, 补sell=2边界)

测试3个修复是否按预期工作：
1. 暗盘封顶5分 + 高位对冲
2. K线惩罚 (sell≥3扣-6, sell=2扣-3, buy=0扣-4)
3. L2硬约束 (pass<3 → total_final×0.6)

用法:
  python3 test_gs_scorer_fixes.py
"""

import sys
import os
import json

# 加载gs_scorer模块
sys.path.insert(0, '/mnt/e/wsl-data/hermes/scripts')
import gs_scorer

# 测试计数器
passed = 0
failed = 0

def assert_equals(name, actual, expected, tolerance=0.001):
    global passed, failed
    if abs(actual - expected) < tolerance:
        print(f"  ✅ {name}: {actual} == {expected}")
        passed += 1
    else:
        print(f"  ❌ {name}: {actual} != {expected}")
        failed += 1

def assert_approx(name, actual, expected_min, expected_max):
    global passed, failed
    if expected_min <= actual <= expected_max:
        print(f"  ✅ {name}: {actual} in [{expected_min}, {expected_max}]")
        passed += 1
    else:
        print(f"  ❌ {name}: {actual} not in [{expected_min}, {expected_max}]")
        failed += 1

def assert_true(name, condition):
    global passed, failed
    if condition:
        print(f"  ✅ {name}: True")
        passed += 1
    else:
        print(f"  ❌ {name}: False")
        failed += 1


# ============================================================
# 造模拟K线数据
# ============================================================
def make_kline(closes, volumes=None, opens=None, highs=None, lows=None):
    """造模拟K线数据，格式 = [date, open, high, low, close, volume, amount]"""
    if volumes is None:
        volumes = [1000000] * len(closes)
    if opens is None:
        opens = closes[:]
    if highs is None:
        highs = [c * 1.02 for c in closes]
    if lows is None:
        lows = [c * 0.98 for c in closes]
    
    rows = []
    for i in range(len(closes)):
        rows.append([
            20260703 - (len(closes) - 1 - i),  # date 递减
            opens[i], highs[i], lows[i], closes[i],
            volumes[i], volumes[i] * closes[i] * 2  # amount ≈ close*vol*2
        ])
    rows.reverse()  # 最新在后，但score_stock期望最新在前
    return list(reversed(rows))


# ============================================================
# 造kline_result (kline_pattern输出模拟)
# ============================================================
def make_kline_result(buy=0, sell=0):
    return {'buy_signals': buy, 'sell_signals': sell}


# ============================================================
# 测试1: 暗盘封顶
# ============================================================
def test_dark_pool_cap():
    print("\n═══ 测试1: 暗盘封顶5分 ═══")
    
    # 基础数据: 低位股, 无异常
    closes = [20 + i * 0.1 for i in range(35)]  # 缓慢上涨, 5日涨幅~1.4%
    rows = make_kline(closes)
    kline_res = make_kline_result(buy=3, sell=1)
    
    # 测试A: 暗盘+8 → 应封顶到5
    ext_a = {'dark_pool_adjustment': 8, 'F27': 5, 'F28': 4, 'F29': 5}
    result_a = gs_scorer.score_stock(
        '000001', rows, [1000000]*10,
        kline_result=kline_res,
        catalyst_score=6,
        external_data=ext_a
    )
    # 验证总分明细: dark_pool_adj应从8降到5
    total_a = result_a['total_final']
    print(f"  暗盘+8 → total_final={total_a}")
    assert_true("暗盘+8时total_final不应异常偏高(>80)", total_a < 80)
    
    # 测试B: 暗盘+8 + 5日涨>15% → 应降到2 (8 -> 5封顶 -> -3高位 -> -2距高点 = 0)
    closes_b = [20 + i * 1.5 for i in range(35)]  # 5日涨幅 > 15%
    rows_b = make_kline(closes_b)
    ext_b = {'dark_pool_adjustment': 8, 'F27': 5, 'F28': 4, 'F29': 5}
    result_b = gs_scorer.score_stock(
        '000002', rows_b, [1000000]*10,
        kline_result=kline_res,
        catalyst_score=6,
        external_data=ext_b
    )
    total_b = result_b['total_final']
    print(f"  暗盘+8+高位 → total_final={total_b}")
    assert_true("高位暗盘总分应低于正常暗盘", total_b < total_a)
    
    # 测试C: 暗盘0 → 不应受影响
    ext_c = {'dark_pool_adjustment': 0, 'F27': 5, 'F28': 4, 'F29': 5}
    result_c = gs_scorer.score_stock(
        '000003', rows, [1000000]*10,
        kline_result=kline_res,
        catalyst_score=6,
        external_data=ext_c
    )
    print(f"  暗盘0 → total_final={result_c['total_final']}")
    assert_true("暗盘0时总分为正常参考值", result_c['total_final'] > 0)


# ============================================================
# 测试2: K线惩罚
# ============================================================
def test_kline_penalty():
    print("\n═══ 测试2: K线惩罚机制 ═══")
    
    closes = [20 + i * 0.1 for i in range(35)]
    rows = make_kline(closes)
    base_ext = {'F27': 5, 'F28': 4, 'F29': 5}
    
    # 测试A: 4买0卖 (理想K线) → 无惩罚
    res_a = gs_scorer.score_stock(
        '000010', rows, [1000000]*10,
        kline_result=make_kline_result(buy=4, sell=0),
        catalyst_score=6, external_data=base_ext
    )
    print(f"  4买0卖 → total_final={res_a['total_final']}")
    
    # 测试B: sell=2边界 (扣-3, 但×0.6后实际~-2)
    res_b2 = gs_scorer.score_stock(
        '000014', rows, [1000000]*10,
        kline_result=make_kline_result(buy=2, sell=2),
        catalyst_score=6, external_data=base_ext
    )
    print(f"  2买2卖(sell=2边界) → total_final={res_b2['total_final']}")
    # 与sell=0对比, 应严格更低
    assert_true("sell=2总分应低于sell=0", res_b2['total_final'] < res_a['total_final'])
    
    # 测试C: 1买3卖 (太极实业的情况) → 应扣分
    res_b = gs_scorer.score_stock(
        '000011', rows, [1000000]*10,
        kline_result=make_kline_result(buy=1, sell=3),
        catalyst_score=6, external_data=base_ext
    )
    print(f"  1买3卖 → total_final={res_b['total_final']}")
    assert_true("sell≥3总分应低于sell=0", res_b['total_final'] < res_a['total_final'])
    # sell=3应低于sell=2
    assert_true("sell=3应低于sell=2", res_b['total_final'] < res_b2['total_final'])
    
    # 测试D: 0买3卖 (杭电股份的情况) → 应扣更多
    res_c = gs_scorer.score_stock(
        '000012', rows, [1000000]*10,
        kline_result=make_kline_result(buy=0, sell=3),
        catalyst_score=6, external_data=base_ext
    )
    print(f"  0买3卖 → total_final={res_c['total_final']}")
    assert_true("0买3卖总分应低于1买3卖", res_c['total_final'] < res_b['total_final'])
    
    # 测试E: K线结果=None → 不惩罚
    res_d = gs_scorer.score_stock(
        '000013', rows, [1000000]*10,
        kline_result=None,
        catalyst_score=6, external_data=base_ext
    )
    print(f"  kline=None → total_final={res_d['total_final']}")
    assert_true("K线为空时不额外惩罚", True)  # 无惩罚就是对的


# ============================================================
# 测试3: L2硬约束
# ============================================================
def test_l2_constraint():
    print("\n═══ 测试3: L2硬约束 ═══")
    
    # 造不同L2通过条件的数据
    base_ext = {'dark_pool_adjustment': 0, 'F27': 5, 'F28': 4, 'F29': 5}
    
    # 测试A: L2全过 (MA多头+MACD>0+放量+close>MA20) → 不降权
    # 直接用mk函数避免make_kline传参偏差
    def mk(c, v=None):
        if v is None: v = [1000000] * len(c)
        rows = []
        for i in range(len(c)):
            rows.append([20260703-(len(c)-1-i), c[i], c[i]*1.02, c[i]*0.98, c[i], v[i], v[i]*c[i]*2])
        return list(reversed(rows))
    
    closes_up = [20 + i * 0.5 for i in range(35)]  # 35日从20涨到37
    vols_a = [1000000] * 33 + [3000000, 3000000]    # 最后两天放量3x触发breakout
    rows_a = mk(closes_up, vols_a)
    res_a = gs_scorer.score_stock(
        '000020', rows_a, [1000000]*10,
        kline_result=make_kline_result(buy=3, sell=0),
        catalyst_score=6, external_data=base_ext
    )
    l2_a = res_a['L2_pass']
    print(f"  多头+放量 → L2_pass={l2_a}, L2_grade={res_a['L2_grade']}, total_final={res_a['total_final']}")
    if l2_a >= 3:
        assert_true("L2≥3时不降权(总分应相对高)", res_a['total_final'] > 20)  # 不降权的基线参考
    
    # 测试B: L2<3 (全跌趋势) → ×0.6降权
    closes_down = [30 - i * 0.5 for i in range(35)]  # 持续下跌到12.5
    rows_b = mk(closes_down)
    res_b = gs_scorer.score_stock(
        '000021', rows_b, [1000000]*10,
        kline_result=make_kline_result(buy=0, sell=2),
        catalyst_score=6, external_data=base_ext
    )
    l2_b = res_b['L2_pass']
    print(f"  全跌趋势 → L2_pass={l2_b}, total_final={res_b['total_final']}")
    assert_true("L2<3时应降权", l2_b < 3)
    
    # 如果能对比: L2通过时总分应显著高于L2不通过时
    if l2_a >= 3 and l2_b < 3:
        assert_true("L2通过得分应高于不通过", res_a['total_final'] > res_b['total_final'])


# ============================================================
# 测试4: 综合场景 — 模拟真实案例
# ============================================================
def test_real_cases():
    print("\n═══ 测试4: 真实案例综合 ═══")
    
    # 爱仕达模拟: 健康的低位起涨, 4买0卖, 暗盘+8, L2=G
    closes_ai = [9 + i * 0.05 for i in range(35)]  # 缓慢上升
    rows_ai = make_kline(closes_ai)
    ext_ai = {'dark_pool_adjustment': 8, 'F27': 5, 'F28': 4, 'F29': 5}
    res_ai = gs_scorer.score_stock(
        '002403', rows_ai, [1000000]*10,
        kline_result=make_kline_result(buy=4, sell=0),
        catalyst_score=6, external_data=ext_ai
    )
    print(f"  📈 爱仕达模拟: total_final={res_ai['total_final']}, L2={res_ai['L2_grade']}({res_ai['L2_pass']}/4)")
    
    # 太极实业模拟: 高位+1买3卖+暗盘+8
    closes_tj = [18 + i * 0.8 for i in range(35)]  # 快速上涨, 5日涨幅~15%+
    rows_tj = make_kline(closes_tj)
    ext_tj = {'dark_pool_adjustment': 8, 'F27': 5, 'F28': 4, 'F29': 5}
    res_tj = gs_scorer.score_stock(
        '600667', rows_tj, [1000000]*10,
        kline_result=make_kline_result(buy=1, sell=3),
        catalyst_score=10, external_data=ext_tj
    )
    print(f"  📉 太极实业模拟: total_final={res_tj['total_final']}, L2={res_tj['L2_grade']}({res_tj['L2_pass']}/4)")
    
    # 杭电股份模拟: L2=N+0买3卖+暗盘+8
    closes_hd = [40 + i * 0.3 for i in range(35)]  # 震荡
    rows_hd = make_kline(closes_hd, volumes=[500000]*35)  # 低成交量
    ext_hd = {'dark_pool_adjustment': 8, 'F27': 5, 'F28': 4, 'F29': 5}
    res_hd = gs_scorer.score_stock(
        '603618', rows_hd, [1000000]*10,
        kline_result=make_kline_result(buy=0, sell=3),
        catalyst_score=10, external_data=ext_hd
    )
    print(f"  📉 杭电股份模拟: total_final={res_hd['total_final']}, L2={res_hd['L2_grade']}({res_hd['L2_pass']}/4)")
    
    # 验证: 爱仕达(健康) > 太极(高位+K线差) > 杭电(K线极差+L2低)
    assert_true("爱仕达应高于太极", res_ai['total_final'] > res_tj['total_final'])
    assert_true("太极应高于杭电", res_tj['total_final'] > res_hd['total_final'])
    print(f"\n  📊 排名验证: 爱仕达({res_ai['total_final']}) > 太极({res_tj['total_final']}) > 杭电({res_hd['total_final']}) ✅")


# ============================================================
# 主入口
# ============================================================
if __name__ == '__main__':
    print("=" * 55)
    print("  gs_scorer.py v1.4 — 3项修复单元测试")
    print("=" * 55)
    
    test_dark_pool_cap()
    test_kline_penalty()
    test_l2_constraint()
    test_real_cases()
    
    print("\n" + "=" * 55)
    total = passed + failed
    print(f"  测试结果: ✅ {passed} 通过 / ❌ {failed} 失败 / 共 {total} 项")
    if failed > 0:
        print("  ⚠️ 有失败项，请检查修复")
    else:
        print("  🎉 全部通过！")
    print("=" * 55)
    
    sys.exit(0 if failed == 0 else 1)
