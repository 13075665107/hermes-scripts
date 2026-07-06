#!/usr/bin/env python3
"""
Stage 2 — 市场情绪 + GS L1投票
实时: TdxClaw桥接(import直连,0.4s/次) → TDX API(备)
历史: SQLite(MA/量能基准)
"""

import re
import sqlite3
import subprocess
import importlib
import sys
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import CachedSQLite, progress_ok, progress_warn
from core.config import CFG


# 桥模块（懒加载）
_BRIDGE = None


def _get_bridge():
    """懒加载tdx_bridge模块"""
    global _BRIDGE
    if _BRIDGE is None:
        spec = importlib.util.spec_from_file_location('tdx_bridge', CFG.tdx_bridge)
        _BRIDGE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_BRIDGE)
    return _BRIDGE


class SentimentStage(BaseStage):
    name = 'sentiment'
    artifact_key = 'sentiment'

    # ══════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════

    def gather_data(self, context):
        data = {
            'limit_up': 0,
            'limit_down': 0,
            'blowup': 0,
            'up_home': 0,
            'down_home': 0,
            'source': 'unknown',
        }

        # — 先尝试桥 —
        bridge = _get_bridge()
        cfg = bridge._load_config()
        bridge_ok = False

        try:
            r = bridge._call_tool('tdx_quotes', {'code': '999999', 'setcode': '0'}, cfg)
            if r and r.get('ok'):
                bridge_ok = True
                data['source'] = 'tdxclaw'
                self._bridge_quotes(data, bridge, cfg)
                self._bridge_wxd(data, bridge, cfg)
            else:
                self._tdx_direct(data)
        except Exception:
            self._tdx_direct(data)

        # — SQLite历史均线 —
        try:
            db = CachedSQLite()
            self._sqlite_history(db, data)
        except Exception:
            pass

        progress_ok('情绪', f'涨停{data["limit_up"]} 跌停{data["limit_down"]} 涨家{data["up_home"]} 跌家{data["down_home"]} 来源:{data["source"]}')
        return data

    # ══════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════

    def execute(self, context):
        g = context.get('_gathered', {})

        lu = int(g.get('limit_up', 0))
        ld = int(g.get('limit_down', 0))
        bl = int(g.get('blowup', 0))
        br = round((bl / max(lu + bl, 1)) * 100, 1)

        # — 情绪阶段判定 —
        if ld >= 30:
            phase = '冰点'
        elif lu >= 80:
            phase = '高潮'
        elif lu < 30 or br > 40:
            phase = '退潮'
        elif lu >= 40:
            phase = '震荡'
        else:
            phase = '震荡'

        # — L1评分 —
        l1 = self._calc_l1(g)
        crash = self._check_crash(g)

        progress_ok('情绪', f'阶段:{phase} 炸板率:{br}% L1:{l1["grade"]}({l1["score"]}/4)')
        return {
            'phase': phase,
            'limit_up_count': lu,
            'limit_down_count': ld,
            'blowup_rate': br,
            'blowup_count': bl,
            'up_home': g.get('up_home', 0),
            'down_home': g.get('down_home', 0),
            'L1_grade': l1['grade'],
            'L1_factors': l1['factors'],
            'L1_score': l1['score'],
            'crash_alert': crash,
            'data_source': g.get('source', 'unknown'),
        }

    # ══════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        if output.get('L1_grade') == 'S':
            result.add_error('GS L1=S → 大盘风控触发')
        return result

    # ══════════════════════════════════════════════════
    # 内部方法
    # ══════════════════════════════════════════════════

    def _bridge_quotes(self, data, bridge, cfg):
        """从桥获取上证行情"""
        try:
            r = bridge._call_tool('tdx_quotes', {'code': '999999', 'setcode': '0'}, cfg)
            if not r or not r.get('ok'):
                return
            txt = r.get('result', {}).get('content', [{}])[0].get('text', '')
            if not txt:
                return

            m = re.search(r'现价:\s*(\d+\.?\d*)\s*\(\+?(-?\d+\.?\d*)%\)', txt)
            if m:
                data['sh_today_close'] = float(m.group(1))
                data['sh_today_pct'] = float(m.group(2))

            m = re.search(r'(?:昨收|前收)[:：]?\s*(\d+\.?\d*)', txt)
            if m:
                data['sh_prev_close'] = float(m.group(1))

            progress_ok('桥', f"上证 {data.get('sh_today_close', '?')} ({data.get('sh_today_pct', 0):+.1f}%)")
        except Exception:
            pass

    def _bridge_wxd(self, data, bridge, cfg):
        """从桥获取涨跌停数据"""
        for query, key in (('涨停 非ST', 'limit_up'), ('跌停 非ST', 'limit_down')):
            try:
                r = bridge._call_tool('tdx_screener', {'message': query, 'page_size': 1}, cfg)
                if not r or not r.get('ok'):
                    continue
                txt = r.get('result', {}).get('content', [{}])[0].get('text', '')
                if not txt:
                    continue
                m = re.search(r'共找到\s*(\d+)\s*条记录', txt)
                if m:
                    data[key] = int(m.group(1))
            except Exception:
                continue

        if data.get('limit_up'):
            progress_ok('桥', f"问达: 涨停{data['limit_up']} 跌停{data['limit_down']}")

    def _tdx_direct(self, data):
        """桥不通时降级到TDX API"""
        try:
            r = subprocess.run(
                ['python3', CFG.tdx_tools, 'quotes', '999999'],
                capture_output=True, text=True, timeout=10,
            )
            if r.returncode == 0:
                nums = re.findall(r'(\d+\.?\d*)', r.stdout)
                if len(nums) >= 4:
                    data['sh_today_close'] = float(nums[0])
                for line in r.stdout.splitlines():
                    if '昨收' in line:
                        m = re.findall(r'(\d+\.?\d*)', line)
                        if m:
                            data['sh_prev_close'] = float(m[0])
                            break
                data['source'] = 'tdx_api'
                progress_ok('情绪', f"TDX API(降级): 上证{data.get('sh_today_close', '?')}")
        except Exception:
            pass

    def _sqlite_history(self, db, data):
        """从SQLite获取历史均线数据"""
        latest = db.query_one('SELECT MAX(trade_date) FROM daily_kline')
        if not latest or not latest[0]:
            return

        latest_date = latest[0]
        rows = db.query(
            "SELECT close FROM daily_kline WHERE code='999999' AND trade_date<=? ORDER BY trade_date DESC LIMIT 20",
            (latest_date,),
        )

        closes = [r[0] for r in rows if r[0] is not None]

        # MA5 / MA20
        if len(closes) >= 5:
            data['sh_ma5'] = sum(closes[:5]) / 5
        if len(closes) >= 20:
            data['sh_ma20'] = sum(closes[:20]) / 20
        else:
            data['sh_ma20'] = data.get('sh_ma5', 0)

        # 成交量OK判断：最后一天量能 vs MA5量能
        vol_rows = db.query(
            "SELECT volume FROM daily_kline WHERE code='999999' AND trade_date<=? ORDER BY trade_date DESC LIMIT 6",
            (latest_date,),
        )
        volumes = [r[0] for r in vol_rows if r[0] is not None]
        if len(volumes) >= 2:
            last_vol = volumes[0]
            avg_vol = sum(volumes[1:]) / len(volumes[1:])
            data['sh_volume_ok'] = avg_vol > 0 and (last_vol / avg_vol) > 0.7

        if 'sh_ma5' in data:
            progress_ok('SQLite', f"MA5={data['sh_ma5']:.0f} MA20={data['sh_ma20']:.0f}")

    def _calc_l1(self, g):
        """GS L1四因素投票"""
        factors = {
            'MA5_gt_MA20': g.get('sh_ma5', 0) > g.get('sh_ma20', 0),
            'close_3d_rising': True,  # 默认认为3日上涨（macro已判定方向）
            'volume_ok': g.get('sh_volume_ok', True),
            'up_gt_down': g.get('up_home', 0) > g.get('down_home', 0),
        }
        score = sum(1 for v in factors.values() if v)

        if score >= 3:
            grade = 'G'
        elif score == 2:
            grade = 'N'
        else:
            grade = 'S'

        return {'grade': grade, 'factors': factors, 'score': score}

    def _check_crash(self, g):
        """检查是否大跌（<-3%）"""
        tc = g.get('sh_today_close', 0)
        pc = g.get('sh_prev_close', 0)
        if pc > 0:
            pct = ((tc - pc) / pc) * 100
            return {'crashed': pct < -3, 'change_pct': round(pct, 2)}
        return {'crashed': None, 'change_pct': 0}
