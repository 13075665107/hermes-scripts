#!/usr/bin/env python3
"""
Stage 7 — 外部数据批量注入 (external.json)

从iWenCai批量查询候选股的外部因子数据并合并暗盘调整信号。
因子默认值(评分):
  - 存活性因子(默认3/5): F2涨跌幅 F4换手率 F11量比 F15振幅 F16成交额 F19流通市值
  - 方向性因子(默认5): F27主力资金 F29大单净额 F30 F31
  - 特殊因子: seal_ratio封单比 turnover换手率
"""

import json
import subprocess
import re
import os
from pathlib import Path
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import (
    run_subprocess, json_parse_safe, progress_ok, progress_warn,
    BridgeClient,
)

IWENCAI_CLI = '/mnt/e/ai-shared-vault/skills/hithink-market-query/scripts/cli.py'
BATCH_SIZE = 10


def _default_external():
    """外部因子默认值（iWenCai查询失败的保底值）。"""
    return {
        'F2': 3,
        'F4': 3,
        'F11': 3,
        'F15': 3,
        'F16': 3,
        'F19': 3,
        'F27': 5,
        'F28': 0,
        'F29': 5,
        'F30': 5,
        'F31': 5,
        'seal_ratio': 0,
        'turnover': 5,
        'dark_pool_adjustment': 0,
    }


class ExternalStage(BaseStage):
    """外部数据批量注入Stage。"""

    name = 'external'
    artifact_key = 'external'

    def __init__(self):
        super().__init__()
        self.bridge = BridgeClient()

    # ══════════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════════

    def gather_data(self, context):
        """从候选池提取待注入股票列表。"""
        pool = context.get('candidate_pool', {})
        candidates = pool.get('candidates', [])
        codes = [c.get('code', '') for c in candidates if c.get('code')]
        progress_ok(self.name, f'候选池 {len(codes)} 只准备外部数据注入')
        return {'codes': codes}

    # ══════════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════════

    def execute(self, context):
        """批量注入外部数据。"""
        g = context.get('_gathered', {})
        codes = g.get('codes', [])

        if not codes:
            progress_warn(self.name, '候选池为空，跳过外部数据注入')
            return {'external_data': {}, 'completeness': 0.0}

        # 优先: 从桥获取外部数据
        external_data = self._try_bridge_external(codes)

        # 降级: 从iWenCai批量查询获取
        if not external_data:
            external_data = self._try_iwencai_batch(codes)

        # 合并暗盘调整
        self._merge_dark_pool(context, codes, external_data)

        # 缺失填充默认值
        for code in codes:
            if code not in external_data:
                external_data[code] = _default_external()

        # 计算完整度
        total = len(codes)
        filled = sum(1 for c in codes
                     if c in external_data
                     and external_data[c].get('F27', 0) != 5)  # 非默认=有真实数据
        completeness = filled / max(total, 1)

        progress_ok(self.name,
                    f'外部数据: {filled}/{total} 非默认, 完整度{completeness:.0%}')

        return {
            'external_data': external_data,
            'completeness': round(completeness, 2),
        }

    # ══════════════════════════════════════════════════════
    # 数据源
    # ══════════════════════════════════════════════════════

    def _try_bridge_external(self, codes):
        """尝试从桥获取外部因子数据。"""
        result = self.bridge.get_external_data(codes)
        if result and isinstance(result, dict) and any(
            k in result for k in codes
        ):
            progress_ok(self.name, '桥返回外部数据')
            return result
        return {}

    def _try_iwencai_batch(self, codes):
        """批量iWenCai查询外部因子。"""
        api_key = self._get_api_key()
        if not api_key:
            progress_warn(self.name, 'iWenCai密钥不可用')
            return {}

        external_data = {}
        total_batches = (len(codes) - 1) // BATCH_SIZE + 1

        for batch_idx in range(total_batches):
            start = batch_idx * BATCH_SIZE
            end = start + BATCH_SIZE
            batch = codes[start:end]
            code_str = ','.join(batch)

            query = (
                f'{code_str} '
                f'现价,涨跌幅,换手率,主力资金流向,大单净额,量比,振幅,'
                f'成交额,流通市值,总市值,PE'
            )

            progress_ok(self.name, f'iWenCai批量 {batch_idx+1}/{total_batches}')
            r = subprocess.run(
                ['python3', IWENCAI_CLI, '--api-key', api_key,
                 '--query', query, '--limit', str(len(batch) * 3)],
                capture_output=True, text=True, timeout=45,
            )
            if r.returncode == 0:
                self._parse_batch_result(r.stdout, external_data)

        return external_data

    def _merge_dark_pool(self, context, codes, external_data):
        """合并暗盘分析调整信号。"""
        dark_pool = context.get('dark_pool', {})
        dp_signals = dark_pool.get('dark_pool_signals', [])
        if not dp_signals:
            return

        # dp_signals 是list of dict, 转为 code→adjustment 映射
        dp_map = {}
        for sig in dp_signals:
            if isinstance(sig, dict):
                code = sig.get('code', '')
                adjustment = sig.get('adjustment', 0)
                if code:
                    dp_map[code] = adjustment

        for code in codes:
            if code in dp_map:
                if code not in external_data:
                    external_data[code] = _default_external()
                external_data[code]['dark_pool_adjustment'] = dp_map[code]

    # ══════════════════════════════════════════════════════
    # 解析
    # ══════════════════════════════════════════════════════

    def _parse_batch_result(self, stdout, external_data):
        """解析iWenCai批量查询输出。"""
        parsed = json_parse_safe(stdout)
        if not parsed:
            # 尝试逐行正则解析
            self._parse_line_by_line(stdout, external_data)
            return

        items = []
        if isinstance(parsed, list):
            items = parsed
        elif isinstance(parsed, dict):
            items = parsed.get('datas', parsed.get('data', [parsed]))

        for item in items:
            if not isinstance(item, dict):
                continue
            code = item.get('代码', item.get('code', ''))
            if not code:
                continue

            entry = _default_external()
            # 映射iWenCai字段到F因子
            field_map = {
                '涨跌幅': 'F2', '换手率': 'F4', '量比': 'F11',
                '振幅': 'F15', '成交额': 'F16', '流通市值': 'F19',
                '主力资金流向': 'F27', '大单净额': 'F29',
            }
            for src_key, f_field in field_map.items():
                raw = item.get(src_key, item.get(f'股票代码.{src_key}', None))
                if raw is not None:
                    entry[f_field] = self._score_factor(raw, f_field)

            # 特殊字段
            turnover = item.get('换手率', None)
            if turnover is not None:
                entry['turnover'] = float(str(turnover).replace('%', ''))

            price = item.get('现价', item.get('最新价', None))
            if price is not None:
                entry['price'] = float(str(price).replace(',', ''))

            external_data[code] = entry

    def _parse_line_by_line(self, stdout, external_data):
        """逐行正则解析（JSON解析失败的降级）。"""
        for line in stdout.splitlines():
            code_match = re.search(r'(\d{6})', line)
            if not code_match:
                continue
            code = code_match.group(1)
            if code not in external_data:
                external_data[code] = _default_external()

    @staticmethod
    def _score_factor(raw, f_field):
        """根据因子类型和原始值计算得分(0-10)。"""
        try:
            val = float(str(raw).replace(',', '').replace('%', '').strip())
        except (ValueError, TypeError):
            return 3

        # F2涨跌幅: 正=好, 负=差
        if f_field == 'F2':
            if val > 3: return 8
            elif val > 0: return 6
            elif val > -3: return 4
            else: return 2

        # F4换手率: 适中最好
        if f_field == 'F4':
            if 3 <= val <= 8: return 7
            elif 1 <= val < 3 or 8 < val <= 15: return 5
            else: return 3

        # F27主力资金 / F29大单净额: 正=好
        if f_field in ('F27', 'F29'):
            if val > 0: return 7
            elif val == 0: return 4
            else: return 2

        # F11量比: >1.5放量好
        if f_field == 'F11':
            if val > 2: return 7
            elif val > 1.5: return 6
            elif val > 1: return 5
            elif val > 0.5: return 4
            else: return 2

        # F15振幅: 适中
        if f_field == 'F15':
            if 3 <= val <= 7: return 6
            elif 1 <= val < 3: return 4
            else: return 3

        # F16成交额: 大额好
        if f_field == 'F16':
            if val > 10: return 7
            elif val > 5: return 6
            elif val > 1: return 5
            else: return 3

        # F19流通市值: 中小盘优先
        if f_field == 'F19':
            if 10 <= val <= 100: return 7
            elif 100 < val <= 500: return 5
            elif val < 10: return 4
            else: return 3

        return 3

    # ══════════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════════

    def validate(self, output):
        """完整性检查。"""
        result = ValidatorResult(passed=True, stage_name=self.name)
        completeness = output.get('completeness', 0.0)
        if completeness < 0.3:
            result.add_warning(f'外部数据完整度仅{completeness:.0%}')
        return result

    # ══════════════════════════════════════════════════════
    # recover
    # ══════════════════════════════════════════════════════

    def recover(self, error_result, context):
        """重新生成外部数据。"""
        g = context.get('_gathered', {})
        codes = g.get('codes', [])
        progress_ok(self.name, f'恢复: 重新查询 {len(codes)} 只外部数据')
        # 重新尝试iWenCai批量查询
        result = self._try_iwencai_batch(codes)
        if result:
            return {'external_data': result,
                    'completeness': round(len(result) / max(len(codes), 1), 2)}
        return None

    # ══════════════════════════════════════════════════════
    # 工具方法
    # ══════════════════════════════════════════════════════

    @staticmethod
    def _get_api_key():
        key = os.environ.get('IWENCAI_API_KEY', '')
        if key:
            return key
        env_path = Path('/mnt/e/wsl-data/hermes/.env')
        if env_path.exists():
            for line in env_path.read_text(encoding='utf-8').splitlines():
                if line.startswith('IWENCAI_API_KEY='):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
        return ''
