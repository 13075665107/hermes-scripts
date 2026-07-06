#!/usr/bin/env python3
"""
Stage 7.5 — 多源交叉验证
不同数据源价格一致性:
- TdxClaw桥 vs iWenCai
- 价差≤2% → 通过
- iWenCai不可用时单源验证
"""

import json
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
TDX_TOOLS = '/mnt/e/wsl-data/hermes/scripts/tdx_tools.py'
PRICE_DIFF_THRESHOLD = 0.02  # 2%


class CrossVerifyStage(BaseStage):
    """多源交叉验证Stage — 对比桥和iWenCai价格一致性。"""

    name = 'cross_verify'
    artifact_key = 'cross_verify'

    def __init__(self):
        super().__init__()
        self.bridge = BridgeClient()

    # ══════════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════════

    def gather_data(self, context):
        """从候选池提取待验证股票列表。"""
        pool = context.get('candidate_pool', {})
        candidates = pool.get('candidates', [])
        codes = [c.get('code', '') for c in candidates if c.get('code')]
        progress_ok(self.name, f'候选池 {len(codes)} 只准备交叉验证')
        return {'codes': codes}

    # ══════════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════════

    def execute(self, context):
        """执行多源交叉验证。"""
        g = context.get('_gathered', {})
        codes = g.get('codes', [])

        if not codes:
            progress_warn(self.name, '候选池为空，跳过交叉验证')
            return {
                'verification': {},
                'verified_count': 0,
                'warning_count': 0,
            }

        # 源1: TDX桥报价
        bridge_prices = self._get_bridge_prices(codes)
        # 源2: iWenCai报价
        iwencai_prices = self._get_iwencai_prices(codes)

        verification = {}
        warning_count = 0

        for code in codes:
            bp = bridge_prices.get(code)
            ip = iwencai_prices.get(code)

            result = self._verify_single(code, bp, ip)
            verification[code] = result
            if result.get('status') == '警告':
                warning_count += 1

        verified_count = len(codes)

        progress_ok(self.name,
                    f'TDX({len(bridge_prices)}只) + iWenCai({len(iwencai_prices)}只)')
        if warning_count > 0:
            progress_warn(self.name,
                          f'{warning_count}只警告（价差>{PRICE_DIFF_THRESHOLD*100:.0f}%或无数据）')

        return {
            'verification': verification,
            'verified_count': verified_count,
            'warning_count': warning_count,
        }

    # ══════════════════════════════════════════════════════
    # 数据源
    # ══════════════════════════════════════════════════════

    def _get_bridge_prices(self, codes):
        """通过桥获取TDX实时报价。"""
        result = self.bridge.quotes(codes)
        prices = {}
        for code in codes:
            quotes = result.get('quotes', result)
            if isinstance(quotes, dict):
                q = quotes.get(code, {})
                close = q.get('close', q.get('price', q.get('current', None)))
                if close is not None:
                    prices[code] = float(close)
            elif isinstance(quotes, list):
                for q in quotes:
                    if q.get('code') == code:
                        close = q.get('close', q.get('price',
                                                     q.get('current', None)))
                        if close is not None:
                            prices[code] = float(close)
                            break
        return prices

    def _get_iwencai_prices(self, codes):
        """通过iWenCai获取最新价。"""
        api_key = self._get_iwencai_key()
        if not api_key:
            progress_warn(self.name, 'iWenCai密钥不可用，跳过iWenCai源')
            return {}

        query_str = ','.join(codes[:20]) + ' 最新价'
        result = run_subprocess(
            ['python3', IWENCAI_CLI, '--api-key', api_key,
             '--query', query_str, '--limit', '20'],
            timeout=30,
            label='iwencai_prices',
        )
        if not result['ok']:
            return {}

        parsed = json_parse_safe(result['stdout'])
        if not parsed:
            return {}

        prices = {}
        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                code = item.get('代码', item.get('code', ''))
                price = item.get('最新价', item.get('close', item.get('price', None)))
                if code and price is not None:
                    prices[code] = float(str(price).replace(',', ''))
        elif isinstance(parsed, dict):
            for item in parsed.get('datas', []):
                code = item.get('代码', item.get('code', ''))
                price = item.get('最新价', item.get('close', item.get('price', None)))
                if code and price is not None:
                    prices[code] = float(str(price).replace(',', ''))

        return prices

    # ══════════════════════════════════════════════════════
    # 单股验证
    # ══════════════════════════════════════════════════════

    def _verify_single(self, code, bridge_price, iwencai_price):
        """验证单只股票价格一致性。"""
        if bridge_price is None and iwencai_price is None:
            return {
                'code': code,
                'status': '警告',
                'bridge_price': None,
                'iwencai_price': None,
                'diff_pct': None,
                'message': '⚠️ 无价格数据（两源均不可用）',
            }

        if bridge_price is None:
            return {
                'code': code,
                'status': '单源',
                'bridge_price': None,
                'iwencai_price': iwencai_price,
                'diff_pct': None,
                'message': f'单源(iWenCai): {iwencai_price}',
            }

        if iwencai_price is None:
            return {
                'code': code,
                'status': '单源',
                'bridge_price': bridge_price,
                'iwencai_price': None,
                'diff_pct': None,
                'message': f'单源(TDX): {bridge_price}',
            }

        diff = abs(bridge_price - iwencai_price)
        diff_pct = diff / max(bridge_price, iwencai_price)

        if diff_pct <= PRICE_DIFF_THRESHOLD:
            return {
                'code': code,
                'status': '通过',
                'bridge_price': bridge_price,
                'iwencai_price': iwencai_price,
                'diff_pct': round(diff_pct * 100, 1),
                'message': (f'✅ 一致(TDX: {bridge_price:.2f} vs '
                            f'iWenCai: {iwencai_price:.2f}, '
                            f'差{diff_pct*100:.1f}%)'),
            }
        else:
            return {
                'code': code,
                'status': '警告',
                'bridge_price': bridge_price,
                'iwencai_price': iwencai_price,
                'diff_pct': round(diff_pct * 100, 1),
                'message': (f'价差{diff_pct*100:.1f}% >{PRICE_DIFF_THRESHOLD*100:.0f}% '
                            f'(TDX: {bridge_price:.2f}, '
                            f'iWenCai: {iwencai_price:.2f})'),
            }

    # ══════════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════════

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        wc = output.get('warning_count', 0)
        if wc > 5:
            result.add_warning(
                f'价格交叉验证: {wc}只警告（价差>{PRICE_DIFF_THRESHOLD*100:.0f}%或无数据）'
            )
        return result

    # ══════════════════════════════════════════════════════
    # 工具方法
    # ══════════════════════════════════════════════════════

    @staticmethod
    def _get_iwencai_key():
        """获取iWenCai API密钥。"""
        key = os.environ.get('IWENCAI_API_KEY', '')
        if key:
            return key
        env_path = Path('/mnt/e/wsl-data/hermes/.env')
        if env_path.exists():
            for line in env_path.read_text(encoding='utf-8').splitlines():
                if line.startswith('IWENCAI_API_KEY='):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
        return None
