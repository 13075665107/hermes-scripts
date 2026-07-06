#!/usr/bin/env python3
"""
Stage 6.5 — 暗盘分析 (Dark Pool / Smart Money)
多级容错降级:
  一级(主): smart_money_analyzer CLI → 四场景判断(主力吸筹/出货/散户接盘/多空平衡)
  二级(增强): iWenCai主力资金拆解 → 主力/大单/散户背离识别
  三级(兜底): TDX SQLite成交量分析 → 放量/缩量方向判断
"""

import json
import re
import os
from pathlib import Path
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import (
    run_subprocess, json_parse_safe, progress_ok, progress_warn,
    CachedSQLite,
)

SMART_MONEY_CLI = '/mnt/e/wsl-data/hermes/skills/domain/smart-money-analyzer/scripts/cli.py'
IWENCAI_CLI = '/mnt/e/ai-shared-vault/skills/hithink-market-query/scripts/cli.py'
TDX_TOOLS = '/mnt/e/wsl-data/hermes/scripts/tdx_tools.py'


class DarkPoolStage(BaseStage):
    """暗盘分析Stage — 判断主力资金与散户资金的背离方向。"""

    name = 'dark_pool'
    artifact_key = 'dark_pool'

    # ══════════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════════

    def gather_data(self, context):
        """从候选池提取待分析股票列表。"""
        pool = context.get('candidate_pool', {})
        candidates = pool.get('candidates', [])
        codes = [c.get('code', '') for c in candidates if c.get('code')]
        progress_ok(self.name, f'候选池 {len(codes)} 只准备暗盘分析')
        return {'codes': codes}

    # ══════════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════════

    def execute(self, context):
        """三级容错暗盘分析。"""
        g = context.get('_gathered', {})
        codes = g.get('codes', [])

        if not codes:
            progress_warn(self.name, '候选池为空，跳过暗盘分析')
            return {'dark_pool_signals': [], 'summary': '无候选股'}

        signals = []
        for code in codes:
            signal = self._analyze_single(code)
            signals.append(signal)

        # 汇总判断
        buy_count = sum(1 for s in signals if s.get('signal') in (
            '主力吸筹', '洗盘确认', '合力推进', '建仓加速',
        ))
        sell_count = sum(1 for s in signals if s.get('signal') in (
            '主力出货', '诱多出货', '合力做空',
        ))
        neutral_count = sum(1 for s in signals if s.get('signal') == '多空平衡')

        # 信号排序：买入优先
        signal_order = {'主力吸筹': 0, '洗盘确认': 1, '建仓加速': 2,
                        '合力推进': 3, '多空平衡': 4, '主力出货': 5,
                        '诱多出货': 6, '合力做空': 7}
        signals.sort(key=lambda x: signal_order.get(x.get('signal', ''), 99))

        lines = []
        if buy_count > sell_count:
            lines.append(f'主力吸筹偏强 ({buy_count}买/{sell_count}卖/{neutral_count}中性)')
        elif sell_count > buy_count:
            lines.append(f'主力出货偏强 ({sell_count}卖/{buy_count}买/{neutral_count}中性)')
        else:
            lines.append(f'多空平衡 ({neutral_count}中性, {buy_count}买, {sell_count}卖)')

        summary = ' | '.join(lines)

        progress_ok(self.name, summary)
        return {
            'dark_pool_signals': signals,
            'summary': summary,
        }

    # ══════════════════════════════════════════════════════
    # 三级容错分析
    # ══════════════════════════════════════════════════════

    def _analyze_single(self, code):
        """对单只股票执行三级容错暗盘分析。"""
        # 一级: smart_money_analyzer CLI
        result = self._tier1_smart_money(code)
        if result and result.get('signal') and result['signal'] != '中性':
            result['method'] = 'smart_money_cli'
            return result

        # 二级: iWenCai主力资金拆解
        result = self._tier2_iwencai(code)
        if result and result.get('signal') and result['signal'] != '中性':
            result['method'] = 'iwencai'
            return result

        # 三级: TDX SQLite成交量分析
        result = self._tier3_tdx_volume(code)
        if result and result.get('signal'):
            result['method'] = 'tdx_volume'
            return result

        return {
            'code': code,
            'signal': '中性',
            'method': 'none',
            'adjustment': 0,
            'description': '所有三级暗盘数据源均失败',
        }

    # ── 一级: smart_money_analyzer ──

    def _tier1_smart_money(self, code):
        """调用smart_money_analyzer CLI获取主力方向+暗盘方向。"""
        progress_ok(self.name, f'smart_money {code}: 主力方向+暗盘方向=四场景')
        result = run_subprocess(
            ['python3', SMART_MONEY_CLI, code],
            timeout=15,
            label=f'smart_money {code}',
        )
        if not result['ok']:
            return None

        parsed = json_parse_safe(result['stdout'])
        if not parsed:
            return None

        if isinstance(parsed, dict):
            return self._parse_smart_money_output(code, parsed)
        elif isinstance(parsed, list):
            # 取最后一个有效结果
            for item in reversed(parsed):
                if isinstance(item, dict):
                    return self._parse_smart_money_output(code, item)
        return None

    def _parse_smart_money_output(self, code, parsed):
        """解析smart_money_analyzer输出为统一信号格式。"""
        signal = parsed.get('signal', '中性')
        score_str = parsed.get('score', parsed.get('score_change', '0'))
        adjustment = 0
        try:
            adjustment = float(str(score_str).replace('%', '').strip()) / 100.0
        except (ValueError, TypeError):
            pass

        desc = parsed.get('description', parsed.get('analysis', ''))
        return {
            'code': code,
            'signal': signal,
            'adjustment': adjustment,
            'description': desc or f'smart_money信号: {signal}',
        }

    # ── 二级: iWenCai主力资金拆解 ──

    def _tier2_iwencai(self, code):
        """通过iWenCai查询主力资金流向+大单净额+散户资金→背离判断。"""
        api_key = self._get_iwencai_key()
        if not api_key:
            progress_warn(self.name, 'iWenCai密钥不可用，跳过二级数据源')
            return None

        query_str = f'{code} 主力资金流向,大单净额,散户资金,主力控盘比例'
        progress_ok(self.name, f'iWenCai {code}: 主力资金拆解')

        result = run_subprocess(
            ['python3', IWENCAI_CLI, '--api-key', api_key,
             '--query', query_str, '--limit', '3'],
            timeout=30,
            label=f'iwencai {code}',
        )
        if not result['ok']:
            return None

        parsed = json_parse_safe(result['stdout'])
        if not parsed:
            return None

        return self._interpret_iwencai(code, parsed)

    def _interpret_iwencai(self, code, data):
        """解析iWenCai主力资金拆解结果。"""
        if isinstance(data, list):
            data = data[0] if data else {}
        if not isinstance(data, dict):
            return None

        main_force = self._extract_float(data, '主力资金流向')
        big_order = self._extract_float(data, '大单净额')
        retail = self._extract_float(data, '散户资金')

        signal = '中性'
        adjustment = 0
        desc_parts = []

        if main_force is not None and retail is not None:
            if main_force > 0 and retail < 0:
                signal = '建仓加速'
                adjustment = 0.05
                desc_parts.append(
                    f'主力流入{main_force:.2f}亿+散户流出→建仓')
            elif main_force > 0 and retail > 0:
                signal = '洗盘确认'
                adjustment = 0.03
                desc_parts.append(
                    f'主力{main_force:.0f}万流入+散户抛售→洗盘')
            elif main_force > 0 and big_order is not None and big_order > 0:
                signal = '合力推进'
                adjustment = 0.04
                desc_parts.append(
                    f'主力+大单同步流入→合力做多')
            elif main_force < 0 and retail > 0:
                signal = '诱多出货'
                adjustment = -0.05
                desc_parts.append(
                    f'主力流出{abs(main_force):.0f}万+散户接盘→诱多')
            elif main_force < 0 and big_order is not None and big_order < 0:
                signal = '合力做空'
                adjustment = -0.04
                desc_parts.append(
                    f'主力{abs(main_force):.0f}万+散户同步流出')

        if not desc_parts:
            desc_parts.append('主力/大单/散户三资金流向→四场景')
            desc_parts.append(f'主{main_force} 大{big_order} 散{retail}')

        return {
            'code': code,
            'signal': signal,
            'adjustment': adjustment,
            'description': ' | '.join(desc_parts),
        }

    # ── 三级: TDX SQLite成交量分析 ──

    def _tier3_tdx_volume(self, code):
        """通过TDX本地K线分析最后5天成交量趋势。"""
        progress_ok(self.name, f'TDX {code}: 成交量趋势')
        result = run_subprocess(
            ['python3', TDX_TOOLS, 'local_kline', code, '5'],
            timeout=15,
            label=f'tdx_vol {code}',
        )
        if not result['ok']:
            return None

        parsed = json_parse_safe(result['stdout'])
        if not parsed:
            return None

        return self._interpret_volume(code, parsed)

    def _interpret_volume(self, code, data):
        """解析成交量数据。"""
        vol_ratio = None
        if isinstance(data, dict):
            vol_ratio = self._extract_float(data, '量比')
        elif isinstance(data, list) and data:
            vol_ratio = self._extract_float(data[-1], '量比')

        signal = '中性'
        adjustment = 0
        desc = ''

        if vol_ratio is not None:
            if vol_ratio > 1.5:
                signal = '放量关注'
                adjustment = 0.02
                desc = f'量比{vol_ratio:.1f}>1.5放量→关注'
            elif vol_ratio < 0.5:
                signal = '缩量观望'
                adjustment = -0.02
                desc = f'量比{vol_ratio:.1f}<0.5缩量→观望'
            else:
                desc = f'量比{vol_ratio:.1f}→正常'
        else:
            desc = '所有数据源均不可用'

        return {
            'code': code,
            'signal': signal,
            'adjustment': adjustment,
            'description': desc,
        }

    # ══════════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════════

    def validate(self, output):
        """无数据时警告继续。"""
        result = ValidatorResult(passed=True, stage_name=self.name)
        signals = output.get('dark_pool_signals', [])
        if not signals:
            result.add_warning('暗盘信号为空，所有数据源均不可用')
        elif all(s.get('method') == 'none' for s in signals):
            result.add_warning('所有股票暗盘分析均降级到无数据')
        return result

    # ══════════════════════════════════════════════════════
    # 工具方法
    # ══════════════════════════════════════════════════════

    @staticmethod
    def _extract_float(data, key):
        """从dict安全提取float值。"""
        val = data.get(key, data.get(f'股票代码.{key}', None))
        if val is None:
            return None
        try:
            # 清理字符串：去单位、去百分号
            s = str(val).replace(',', '').replace('亿', '').replace('万', '')
            s = s.replace('%', '').replace('+', '').strip()
            return float(s)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _get_iwencai_key():
        """获取iWenCai API密钥。"""
        # 优先环境变量
        key = os.environ.get('IWENCAI_API_KEY', '')
        if key:
            return key
        # 后备.env文件
        env_path = Path('/mnt/e/wsl-data/hermes/.env')
        if env_path.exists():
            for line in env_path.read_text(encoding='utf-8').splitlines():
                if line.startswith('IWENCAI_API_KEY='):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
        return None
