#!/usr/bin/env python3
"""
Stage 1 — 宏观大盘风向（精简版）
仅判断大盘方向，不浪费积分查CPI/PMI等超短线无关数据
"""

import re
import subprocess
import json
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import run_subprocess, run_python_script, progress_ok, progress_warn
from core.config import CFG


class MacroStage(BaseStage):
    name = 'macro'
    artifact_key = 'macro'

    # ══════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════

    def gather_data(self, context):
        r = run_subprocess(
            ['python3', CFG.tdx_tools, 'local_kline', '999999', '5'],
            timeout=10,
            label='macro_kline',
        )
        return {'kline_raw': r.get('stdout', '')}

    # ══════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════

    def execute(self, context):
        g = context.get('_gathered', {})
        raw = g.get('kline_raw', '')

        # — 解析K线收盘价 —
        orientation = '中性'
        key_events = []
        closes = []

        for line in raw.splitlines():
            nums = re.findall(r'(-?\d+\.?\d*)', line)
            if len(nums) >= 5:
                closes.append(float(nums[3]))

        if len(closes) >= 3:
            if closes[-1] > closes[-3] * 1.02:
                orientation = '偏多'
            elif closes[-1] < closes[-3] * 0.98:
                orientation = '偏空'

        # — 妙想新闻（非阻塞）—
        try:
            r = subprocess.run(
                ['python3', CFG.mx_finance, 'A股 今日要闻 政策'],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0 and r.stdout:
                for line in r.stdout.splitlines()[:5]:
                    line = line.strip()
                    if len(line) > 10 and len(key_events) < 2:
                        key_events.append(line[:80])
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            pass

        # — 美股隔夜 —
        us_overnight = self._fetch_us_overnight()

        progress_ok('宏观', f'大盘方向: {orientation} 事件:{len(key_events)} 美股:{"有" if us_overnight else "无"}')
        return {
            'macro_orientation': orientation,
            'key_events': key_events,
            'us_overnight': us_overnight,
        }

    # ══════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        if not output.get('macro_orientation'):
            result.add_warning('大盘风向未判定')
        return result

    # ══════════════════════════════════════════════════
    # 内部方法
    # ══════════════════════════════════════════════════

    def _fetch_us_overnight(self):
        """拉取美股隔夜板块涨跌"""
        try:
            r = subprocess.run(
                ['python3', CFG.us_overnight, '--json'],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0 and r.stdout:
                return json.loads(r.stdout)
            return None
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError) as e:
            progress_warn('美股', f'获取失败: {e}')
            return {}
        except Exception as e:
            progress_warn('美股', f'未知错误: {type(e).__name__}: {e}')
            return {}
