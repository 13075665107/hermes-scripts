#!/usr/bin/env python3
"""
Stage 17 — Factor Lab 每日回测

基于已采集的因子数据执行每日回测和权重调整。
仅在盘后运行，盘中/非交易日跳过。

依赖: factor_collect, report
"""

from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import run_python_script, progress_ok, progress_warn
from datetime import datetime


class FactorAnalyzeStage(BaseStage):
    """Factor Lab 每日回测 Stage"""

    artifact_key = 'factor_analyze'

    def gather_data(self, context):
        today = datetime.now()
        return {
            'today': today.strftime('%Y%m%d'),
            'weekday': today.weekday(),
            'hour': today.hour,
            'collect_status': context.get('factor_collect', {}).get('status', ''),
        }

    def execute(self, context):
        g = context.get('_gathered', {})
        today = g.get('today', '')
        weekday = g.get('weekday', 0)
        hour = g.get('hour', 0)
        collect_status = g.get('collect_status', '')

        # 非交易日跳过
        if weekday >= 5:
            progress_warn('factor_analyze', '周末跳过')
            return {
                'status': 'skipped',
                'reason': 'weekend',
                'analyzed': False,
            }

        # 盘中跳过
        if 9 <= hour < 16:
            progress_warn('factor_analyze', '交易时间跳过')
            return {
                'status': 'skipped',
                'reason': 'trading_hours',
                'analyzed': False,
            }

        # 如果数据采集被跳过，也跳过分析
        if collect_status == 'skipped':
            progress_warn('factor_analyze', '数据采集已跳过，跳过分析')
            return {
                'status': 'skipped',
                'reason': 'collect_skipped',
                'analyzed': False,
            }

        # Step 1: 每日回测
        progress_ok('factor_analyze', '执行每日回测...')
        daily_result = run_python_script(
            '/mnt/e/CodeBuddywork/hv6/cli.py',
            ['daily'],
            timeout=180,
            label='FactorLab回测',
        )

        # Step 2: 三维共振分析
        progress_ok('factor_analyze', '执行三维共振分析...')
        resonance_result = run_python_script(
            '/mnt/e/CodeBuddywork/hv6/cli.py',
            ['resonance'],
            timeout=120,
            label='三维共振',
        )

        # Step 3: 权重调整
        progress_ok('factor_analyze', '执行权重调整...')
        weight_result = run_python_script(
            '/mnt/e/CodeBuddywork/hv6/cli.py',
            ['weight'],
            timeout=60,
            label='权重调整',
        )

        # Step 4: 淘汰报告
        progress_ok('factor_analyze', '生成淘汰报告...')
        reject_result = run_python_script(
            '/mnt/e/CodeBuddywork/hv6/cli.py',
            ['reject'],
            timeout=30,
            label='淘汰报告',
        )

        results = {
            'status': 'completed',
            'date': today,
            'analyzed': True,
            'steps': {
                'daily': daily_result.get('ok', False),
                'resonance': resonance_result.get('ok', False),
                'weight': weight_result.get('ok', False),
                'reject': reject_result.get('ok', False),
            },
            'updated_at': datetime.now().isoformat(),
        }

        success_count = sum(1 for v in results['steps'].values() if v)
        progress_ok('factor_analyze',
                     f'分析完成: {success_count}/4 步骤成功')
        return results

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        steps = output.get('steps', {})
        failed = [k for k, v in steps.items() if not v]
        if failed:
            result.add_warning(f'以下步骤失败: {", ".join(failed)}')
        return result
