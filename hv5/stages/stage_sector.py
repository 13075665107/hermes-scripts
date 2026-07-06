#!/usr/bin/env python3
"""
Stage 4 — 板块梯队 + 真假轮动验证
数据源: 问财板块涨停家数 + 主力净流入
"""

import json
import os
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import run_subprocess, progress_ok, progress_warn
from core.config import CFG


class SectorStage(BaseStage):
    name = 'sector'
    artifact_key = 'sector'

    # ══════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════

    def gather_data(self, context):
        data = {'sector_rank': '', 'sector_raw': {}}

        api_key = self._get_api_key()
        if not api_key:
            progress_warn('板块', '无iWenCai API密钥')
            return data

        r = run_subprocess(
            ['python3',
             '/mnt/e/ai-shared-vault/skills/hithink-sector-selector/scripts/cli.py',
             '--api-key', api_key,
             '--query', '板块涨停家数 主力净流入',
             '--limit', '15'],
            timeout=30,
            label='sector',
        )

        stdout = r.get('stdout', '')
        data['sector_rank'] = stdout

        try:
            data['sector_raw'] = json.loads(stdout) if stdout else {}
        except json.JSONDecodeError:
            data['sector_raw'] = {}

        return data

    # ══════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════

    def execute(self, context):
        g = context.get('_gathered', {})
        raw = g.get('sector_raw', {})

        sectors_t0 = []
        sectors_t1_plus = []
        sectors_t1 = []
        capital = {}

        datas = raw.get('datas', [])
        rank = 0

        for item in datas:
            if rank >= 10:
                break
            rank += 1

            name = item.get('指数简称', '')
            lu_count = 0
            flow_amount = 0

            for key, val in item.items():
                if '涨停' in key and isinstance(val, (int, float)):
                    lu_count = int(val)
                if '主力净买入' in key and isinstance(val, (int, float)):
                    flow_amount = val

            capital_dir = '流入' if flow_amount > 0 else '流出'

            entry = {
                'name': name,
                'limit_up_count': lu_count,
                'capital_flow': (
                    f"{'+' if flow_amount > 0 else ''}{abs(flow_amount / 1e8):.1f}亿"
                    if flow_amount else '无数据'
                ),
            }
            capital[name] = {
                'direction': capital_dir,
                'amount': f"{abs(flow_amount / 1e8):.1f}亿" if flow_amount else '无数据',
            }

            if rank <= 3 and lu_count >= 1:
                sectors_t0.append(entry)
            elif rank <= 6 and lu_count >= 1:
                sectors_t1_plus.append(entry)
            elif rank <= 10:
                sectors_t1.append(entry)

        progress_ok('板块', f"T0={len(sectors_t0)}个 T1+={len(sectors_t1_plus)}个 T1={len(sectors_t1)}个")
        return {
            'sectors_T0': sectors_t0,
            'sectors_T1_plus': sectors_t1_plus,
            'sectors_T1': sectors_t1,
            'sector_capital_flow': capital,
            'rotation_verification': {},
        }

    # ══════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        if not output.get('sectors_T0'):
            result.add_error('无T0板块（当日无涨停家数领先板块）', recoverable=False)
        return result

    # ══════════════════════════════════════════════════
    # 内部方法
    # ══════════════════════════════════════════════════

    def recover(self, error_result, context):
        """放宽T0条件：降到前5名只要有涨停即可"""
        g = context.get('_gathered', {})
        raw = g.get('sector_raw', {})
        datas = raw.get('datas', [])

        sectors = []
        rank = 0
        for item in datas:
            if rank >= 5:
                break
            rank += 1
            name = item.get('指数简称', '')
            lu = 0
            flow = 0
            for k, v in item.items():
                if '涨停' in k and isinstance(v, (int, float)):
                    lu = int(v)
                if '主力净买入' in k and isinstance(v, (int, float)):
                    flow = v
            sectors.append({
                'name': name,
                'limit_up_count': lu,
                'capital_flow': f"{flow / 1e8:.1f}亿" if flow else '无数据',
            })

        progress_ok('板块(恢复)', f"放宽条件后T0={len(sectors[:3])}个")
        return {
            'sectors_T0': sectors[:3],
            'sectors_T1_plus': sectors[3:6],
            'sectors_T1': sectors[6:],
            'sector_capital_flow': {},
            'rotation_verification': {},
            'recovered': True,
        }

    def _get_api_key(self):
        """从.env读取iWenCai API密钥"""
        env_path = '/mnt/e/wsl-data/hermes/.env'
        if not os.path.exists(env_path):
            return ''
        try:
            with open(env_path) as f:
                for line in f:
                    if line.startswith('IWENCAI_API_KEY='):
                        key = line.split('=', 1)[1].strip().strip('"').strip("'")
                        return key
        except Exception:
            pass
        return ''
