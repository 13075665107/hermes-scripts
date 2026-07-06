#!/usr/bin/env python3
"""
Stage 8 — 调用 gs_scorer.py 评分

依赖: candidate_pool.json + catalyst.json + external.json
输出: score.json (gs_scorer 评分结果)

数据流:
  候选池(codes) + 催化剂(JSON文件) → gs_scorer.py → 评分结果
"""

import json
import os
from pathlib import Path
from datetime import datetime
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import run_python_script, progress_ok, progress_warn
from core.config import CFG


class ScoringStage(BaseStage):
    """gs_scorer.py 评分: F1-F32 + 6模块聚合"""

    name = 'scoring'
    artifact_key = 'score'

    def __init__(self):
        super().__init__()
        self.name = 'scoring'
        self.artifact_key = 'score'
        self.data_dir = Path(CFG.data_dir)

    # ── 数据采集 ──

    def gather_data(self, context):
        """聚合候选人+催化剂+外部数据，准备评分输入"""
        pool = context.get('candidate_pool', {})
        candidates = pool.get('candidates', [])
        codes = [c['code'] for c in candidates if isinstance(c, dict)]

        if not codes:
            progress_warn(self.name, '候选池为空，跳过评分')
            return {'codes': [], 'catalyst_file': '', 'external_file': ''}

        # 写出催化剂文件
        catalyst_data = context.get('catalyst', {})
        catalyst_file = self.data_dir / '_catalyst_input.json'
        self.data_dir.mkdir(parents=True, exist_ok=True)
        catalyst_file.write_text(
            json.dumps(catalyst_data.get('catalyst_scores', {}), ensure_ascii=False),
            encoding='utf-8',
        )

        # 写出外部数据文件
        external_data = context.get('external', {})
        external_file = self.data_dir / '_external_input.json'
        external_file.write_text(
            json.dumps(external_data, ensure_ascii=False),
            encoding='utf-8',
        )

        progress_ok(self.name, f'评分输入: {len(codes)}只, 催化剂文件={catalyst_file.name}')
        return {
            'codes': codes,
            'catalyst_file': str(catalyst_file),
            'external_file': str(external_file),
        }

    # ── 执行 ──

    def execute(self, context):
        """调用 gs_scorer.py 执行评分"""
        g = context.get('_gathered', {})
        codes = g.get('codes', [])

        if not codes:
            return {'results': [], 'scored_count': 0}

        catalyst_file = g.get('catalyst_file', '')
        external_file = g.get('external_file', '')

        # 构建参数
        args = ['--codes', ','.join(codes)]
        if catalyst_file and os.path.exists(catalyst_file):
            args += ['--catalyst', catalyst_file]
        if external_file and os.path.exists(external_file):
            args += ['--external', external_file]

        # 调用评分器
        r = run_python_script(
            CFG.gs_scorer, args,
            timeout=120,
            label='gs_scorer',
        )

        if not r['ok']:
            progress_warn(self.name, f'gs_scorer 执行失败: {r["stderr"][:200]}')
            return {'results': [], 'scored_count': 0}

        # 解析输出
        results = self._parse_output(r['stdout'])
        scored_count = len(results)

        progress_ok(self.name, f'gs_scorer评分: {scored_count}只')
        return {'results': results, 'scored_count': scored_count}

    # ── 校验 ──

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        scored = output.get('scored_count', 0)
        if scored < 1:
            result.add_error('gs_scorer未返回任何有效评分', recoverable=True)
        return result

    # ── 恢复 ──

    def recover(self, error_result, context):
        """评分失败时重试"""
        progress_warn(self.name, '评分失败，重试中...')
        return self.execute(context)

    # ── 输出解析 ──

    def _parse_output(self, stdout):
        """解析 gs_scorer.py 的JSON输出"""
        try:
            data = json.loads(stdout)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                # 可能包装在 results 字段
                return data.get('results', data.get('data', []))
        except (json.JSONDecodeError, TypeError):
            pass
        return []
