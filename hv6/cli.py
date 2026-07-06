#!/usr/bin/env python3
"""
Factor Lab CLI — H-v6 数据驱动因子回测引擎

用法:
  python3 hv6/cli.py <命令> [参数]

命令:
  daily        每日回测 — 基于昨日选股报告执行因子验证
  resonance    三维共振 — 趋势+资金+逻辑三源交叉筛选
  reject       淘汰报告 — 输出低效因子淘汰建议
  weight       权重调整 — 自动调整因子权重
  bootstrap    引导测试 — 蒙特卡洛模拟检验因子显著性
  grid         网格搜索 — 参数空间穷举最优组合
  combo        组合分析 — 多因子组合效果评估
  factor       单因子测试 — 单因子独立回测分析
  collect      数据采集 — 从TDX/Pipeline采集因子数据
  new          新因子测试 — 测试新加入因子有效性
  info         系统信息 — 显示当前因子库和配置
  help         帮助 — 显示此信息
"""

import sys
import os
from pathlib import Path

# 确保 hv6 目录在 Python 路径中
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(Path(__file__).parent))


def cmd_daily():
    """每日回测：基于昨日选股报告执行因子验证"""
    from phase3.daily_runner import DailyRunner
    runner = DailyRunner()
    runner.run()


def cmd_resonance():
    """三维共振：趋势+资金+逻辑三源交叉"""
    from phase3.resonance_filter import main
    main()


def cmd_reject():
    """淘汰报告：输出低效因子淘汰建议"""
    from phase3.rejection_report import main
    main()


def cmd_weight():
    """权重调整：自动调整因子权重"""
    from phase3.weight_adjuster import WeightAdjuster
    wa = WeightAdjuster()
    wa.run()


def cmd_bootstrap():
    """引导测试：蒙特卡洛模拟检验因子显著性"""
    from phase2.bootstrap import BootstrapTester
    bt = BootstrapTester()
    bt.run()


def cmd_grid():
    """网格搜索：参数空间穷举最优组合"""
    from phase2.grid_search import GridSearcher
    gs = GridSearcher()
    gs.run()


def cmd_combo():
    """组合分析：多因子组合效果评估"""
    from phase2.combo_factor import ComboFactorAnalyzer
    cfa = ComboFactorAnalyzer()
    cfa.run()


def cmd_factor():
    """单因子测试：单个因子独立回测"""
    from phase2.single_factor import SingleFactorAnalyzer
    sfa = SingleFactorAnalyzer()
    sfa.run()


def cmd_collect():
    """数据采集：从TDX/Pipeline采集因子数据"""
    from phase1.collector import Collector
    c = Collector()
    c.run()


def cmd_new():
    """新因子测试：测试新加入因子有效性"""
    from phase3.new_factor_test import NewFactorTester
    nft = NewFactorTester()
    nft.run()


def cmd_info():
    """系统信息：显示当前因子库和配置"""
    from phase3.daily_runner import DailyRunner
    runner = DailyRunner()
    runner.show_info()


def cmd_stats():
    """策略统计分析 — 三维透视: 策略×收益×风险(exit_engine)"""
    sys.path.insert(0, str(ROOT_DIR / 'scripts'))
    from strategy_stats import cmd_full
    cmd_full()


def cmd_stats_ssi():
    """策略稳定性指数 SSI"""
    sys.path.insert(0, str(ROOT_DIR / 'scripts'))
    from strategy_stats import cmd_ssi
    cmd_ssi()


def cmd_drift():
    """策略漂移检测 — 检测策略失效信号"""
    sys.path.insert(0, str(ROOT_DIR / 'scripts'))
    from strategy_drift_detector import cmd_detect
    cmd_detect()


def cmd_drift_status():
    """漂移检测 — 数据积累状态"""
    sys.path.insert(0, str(ROOT_DIR / 'scripts'))
    from strategy_drift_detector import cmd_status
    cmd_status()


def cmd_help():
    """显示帮助信息"""
    print(__doc__)
    print("示例:")
    print("  python3 hv6/cli.py daily       # 每日回测")
    print("  python3 hv6/cli.py resonance   # 三维共振筛选")
    print("  python3 hv6/cli.py stats       # 策略统计分析(含SSI)")
    print("  python3 hv6/cli.py ssi         # 仅策略稳定性指数")
    print("  python3 hv6/cli.py drift       # 策略漂移检测")
    print("  python3 hv6/cli.py info        # 系统状态")


COMMANDS = {
    'daily': ('每日回测', cmd_daily),
    'resonance': ('三维共振筛选', cmd_resonance),
    'reject': ('淘汰报告', cmd_reject),
    'weight': ('权重调整', cmd_weight),
    'bootstrap': ('引导测试', cmd_bootstrap),
    'grid': ('网格搜索', cmd_grid),
    'combo': ('组合分析', cmd_combo),
    'factor': ('单因子测试', cmd_factor),
    'collect': ('数据采集', cmd_collect),
    'new': ('新因子测试', cmd_new),
    'info': ('系统信息', cmd_info),
    'stats': ('策略智能报告(含SSI)', cmd_stats),
    'ssi': ('策略稳定性指数', cmd_stats_ssi),
    'drift': ('策略漂移检测', cmd_drift),
    'drift-status': ('漂移检测数据状态', cmd_drift_status),
    'help': ('帮助', cmd_help),
}


def main():
    if len(sys.argv) < 2:
        cmd_help()
        return

    cmd = sys.argv[1].lower()
    if cmd not in COMMANDS:
        print(f"未知命令: {cmd}")
        print(f"可用命令: {', '.join(COMMANDS.keys())}")
        return

    desc, func = COMMANDS[cmd]
    print(f"[Factor Lab] 执行: {desc}")
    func()


if __name__ == '__main__':
    main()
