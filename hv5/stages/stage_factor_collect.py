#!/usr/bin/env python3
"""
Stage 16 — Factor Lab 数据采集

从Pipeline产出（rec_{date}.json）采集因子数据到factorlab.db。
仅在盘后运行，盘中/非交易日跳过。

依赖: report
"""

from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import run_python_script, progress_ok, progress_warn
from datetime import datetime


class FactorCollectStage(BaseStage):
    """Factor Lab 数据采集 Stage"""

    artifact_key = 'factor_collect'

    def gather_data(self, context):
        today = datetime.now()
        return {
            'today': today.strftime('%Y%m%d'),
            'weekday': today.weekday(),
            'hour': today.hour,
        }

    def execute(self, context):
        g = context.get('_gathered', {})
        today = g.get('today', '')
        weekday = g.get('weekday', 0)
        hour = g.get('hour', 0)

        # 非交易日跳过
        if weekday >= 5:
            progress_warn('factor_collect', '周末跳过')
            return {
                'status': 'skipped',
                'reason': 'weekend',
                'collected': False,
                'updated_at': datetime.now().isoformat(),
            }

        # 盘中跳过（9:00-15:30 交易时间不采集）
        if 9 <= hour < 16:
            progress_warn('factor_collect', '交易时间跳过（盘后运行）')
            return {
                'status': 'skipped',
                'reason': 'trading_hours',
                'collected': False,
                'updated_at': datetime.now().isoformat(),
            }

        # 执行数据采集
        progress_ok('factor_collect', f'开始采集 {today} 因子数据...')
        result = run_python_script(
            '/mnt/e/CodeBuddywork/hv6/cli.py',
            ['collect', '--date', today],
            timeout=120,
            label='FactorLab收集',
        )

        if result.get('ok'):
            progress_ok('factor_collect', '数据采集完成')
            return {
                'status': 'completed',
                'collected': True,
                'date': today,
                'output': result['stdout'][:500],
                'updated_at': datetime.now().isoformat(),
            }

        progress_warn('factor_collect', '数据采集失败')
        return {
            'status': 'failed',
            'collected': False,
            'date': today,
            'error': result['stderr'][:200],
            'updated_at': datetime.now().isoformat(),
        }

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        if output.get('status') == 'failed':
            result.add_warning('Factor Lab 数据采集失败')
        return result
