# Source Generated with Decompyle++
# File: daily_runner.cpython-312.pyc (Python 3.12)

'''
每日自动调度 — Phase 3
=======================
盘后一键: 采集数据 + 单因子回测 + 权重建议
'''
import sys
import os
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from phase1.collector import Collector
from phase2.single_factor import SingleFactorAnalyzer
from phase3.weight_adjuster import WeightAdjuster

class DailyRunner:
    '''每日自动回测调度'''
    
    def __init__(self, quiet = False):
        self.quiet = quiet

    
    def run(self):
        '''盘后一键执行'''
        today = int(datetime.now().strftime('%Y%m%d'))
        if not self.quiet:
            print('╔══════════════════════════════════╗')
            print('║  Factor Lab 每日自动回测        ║')
            print(f'''║  日期: {today}                   ║''')
            print('╚══════════════════════════════════╝\n')
        if not self.quiet:
            print('[1/3] 数据采集...')
        c = Collector(quiet = self.quiet)
        c.collect()
        if not self.quiet:
            print('\n[2/3] 单因子回测...')
        analyzer = SingleFactorAnalyzer()
        results = analyzer.run()
        if results:
            if not self.quiet:
                print('  (因子分析跳过 — 收益数据未就绪)')
                print(f'''\n{'=================================================='}''')
                print('  每日回测部分完成 (收益需等K线同步)')
                print(f'''{'=================================================='}''')
            return None
        if not self.quiet:
            print('\n[3/3] 权重变化检测...')
        adjuster = WeightAdjuster()
        adjuster.preview()
        if not self.quiet:
            print(f'''\n{'=================================================='}''')
            print('  每日回测完成')
            print(f'''{'=================================================='}''')
            return None
        return None
        if results:
            pass
        if Exception:
            e = results
            print(f'''  ⚠️ 采集失败: {e}''')
            e = None
            del e
            return None
            e = None
            del e


if __name__ == '__main__':
    runner = DailyRunner()
    runner.run()
    return None
