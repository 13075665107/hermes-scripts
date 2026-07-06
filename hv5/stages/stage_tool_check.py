#!/usr/bin/env python3
"""
Stage 0 — 工具预检 + 数据日期校验

检查所有核心工具的可用性，验证数据日期新鲜度。
任一核心工具不可用 + 数据日期落后>1天 → Pipeline终止。
"""

import json
import subprocess
from pathlib import Path
from datetime import datetime
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult, validate_data_freshness, STAGE_SCHEMAS


class ToolCheckStage(BaseStage):
    name = "tool_check"
    artifact_key = "tool_check"

    def __init__(self):
        super().__init__()
        self.name = "tool_check"
        self.artifact_key = "tool_check"

    # ── 工具检测 ──────────────────────────────────

    def _ping_bridge(self) -> bool:
        """检测TdxClaw桥是否在线（HTTP ping）"""
        from core.common import BridgeClient
        try:
            bridge = BridgeClient()
            ok = bridge.ping()
            if ok:
                print("  ✅ [桥] TdxClaw桥在线")
            else:
                print("  ❌ [桥] TdxClaw桥无响应")
            return ok
        except Exception as e:
            print(f"  ❌ [桥] TdxClaw桥异常: {e}")
            return False

    def _check_sqlite(self) -> bool:
        """检测TDX SQLite数据库是否可读"""
        from core.common import CachedSQLite
        try:
            db = CachedSQLite()
            rows = db.query("SELECT COUNT(*) FROM stocks")
            if rows:
                count = rows[0][0]
                print(f"  ✅ [SQLite] stocks表可用 ({count}只)")
                return True
            print("  ❌ [SQLite] stocks表为空")
            return False
        except Exception as e:
            print(f"  ❌ [SQLite] 数据库异常: {e}")
            return False

    def _check_iwencai(self) -> bool:
        """检测iWenCai API密钥是否有效"""
        from core.common import get_iwencai_api_key
        try:
            key = get_iwencai_api_key()
            if key:
                print(f"  ✅ [iWenCai] 密钥存在 (len={len(key)})")
                return True
            print("  ❌ [iWenCai] 未找到有效密钥")
            return False
        except Exception as e:
            print(f"  ❌ [iWenCai] 异常: {e}")
            return False

    def _check_miaoxiang(self) -> bool:
        """检测妙想API密钥是否有效"""
        from core.common import get_mx_api_key
        try:
            key = get_mx_api_key()
            if key:
                print(f"  ✅ [妙想] 密钥存在 (len={len(key)})")
                return True
            print("  ❌ [妙想] 未找到有效密钥")
            return False
        except Exception as e:
            print(f"  ❌ [妙想] 异常: {e}")
            return False

    def _check_kline(self) -> bool:
        """检测kline_pattern.py是否可用"""
        from core.config import CFG
        try:
            r = subprocess.run(
                ['python3', CFG.kline_pattern, '600519'],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0 and len(r.stdout) > 50:
                print(f"  ✅ [K线] kline_pattern.py 正常")
                return True
            print(f"  ❌ [K线] 返回码={r.returncode}, 输出={len(r.stdout)}字符")
            return False
        except subprocess.TimeoutExpired:
            print("  ❌ [K线] 超时 (15s)")
            return False
        except Exception as e:
            print(f"  ❌ [K线] 异常: {e}")
            return False

    def _check_gs_scorer(self) -> bool:
        """检测gs_scorer.py是否可用"""
        from core.config import CFG
        try:
            r = subprocess.run(
                ['python3', CFG.gs_scorer, '--help'],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0 and len(r.stdout) > 50:
                print(f"  ✅ [评分器] gs_scorer.py 正常")
                return True
            print(f"  ❌ [评分器] 返回码={r.returncode}")
            return False
        except subprocess.TimeoutExpired:
            print("  ❌ [评分器] 超时 (15s)")
            return False
        except Exception as e:
            print(f"  ❌ [评分器] 异常: {e}")
            return False

    def _get_data_date(self) -> str:
        """从SQLite获取最新数据日期"""
        from core.common import CachedSQLite
        try:
            db = CachedSQLite()
            row = db.query_one(
                "SELECT MAX(trade_date) FROM kline_daily"
            )
            if row and row[0]:
                from core.config import CFG
                print(f"  📅 [数据日期] {row[0]}")
                return str(row[0])
        except Exception:
            pass
        return ""

    # ── 生命周期 ──────────────────────────────────

    def gather_data(self, context):
        print("══════ Stage 0: 工具预检 ══════")
        print()

        # 指令Step -3: 交易日判断
        from core.common import run_python_script
        td = run_python_script(
            '/mnt/e/CodeBuddywork/scripts/is_trading_day.py', [],
            timeout=10, label='交易日'
        )
        is_trading = td.get('ok', False)
        print(f"  交易日: {'是' if is_trading else '否(走SQLite兜底)'}")

        tools = {
            'bridge': self._ping_bridge(),
            'sqlite': self._check_sqlite(),
            'iwencai': self._check_iwencai(),
            'miaoxiang': self._check_miaoxiang(),
            'kline': self._check_kline(),
            'gs_scorer': self._check_gs_scorer(),
        }

        # 指令Step -3: 数据验证闸门
        dg = run_python_script(
            '/mnt/e/CodeBuddywork/scripts/data_gate.py', [],
            timeout=15, label='数据闸门'
        )
        data_gate_ok = dg.get('ok', False)

        data_date = self._get_data_date()

        # 额外工具检测（软检查，不计入关键字段）
        from core.config import CFG
        extra = {}
        extra['dark_pool'] = Path(CFG.tdx_tools).exists()
        extra['us_overnight'] = Path(CFG.us_overnight).exists()

        print()
        # 汇总
        ok_count = sum(1 for v in tools.values() if v)
        total = len(tools)
        print(f"  工具状态: {ok_count}/{total} 可用")
        if data_date:
            print(f"  最新数据日期: {data_date}")

        return {
            'tools': tools,
            'data_date': data_date,
            'extra': extra,
            'is_trading_day': is_trading,
            'data_gate_ok': data_gate_ok,
        }

    def execute(self, context):
        g = context.get('_gathered', {})
        tools = g.get('tools', {})
        data_date = g.get('data_date', '')
        extra = g.get('extra', {})

        data_fresh_ok = False
        if data_date:
            data_fresh_ok = validate_data_freshness(data_date, tolerance_days=1)

        # 检查所有工具
        tdx_api_ok = tools.get('bridge', False)
        tdx_sqlite_ok = tools.get('sqlite', False)
        iwencai_ok = tools.get('iwencai', False)
        miaoxiang_ok = tools.get('miaoxiang', False)
        kline_ok = tools.get('kline', False)
        gs_scorer_ok = tools.get('gs_scorer', False)

        result = {
            'tdx_api': tdx_api_ok,
            'tdx_sqlite': tdx_sqlite_ok,
            'iwencai': iwencai_ok,
            'miaoxiang': miaoxiang_ok,
            'kline_pattern': kline_ok,
            'gs_scorer': gs_scorer_ok,
            'data_date': data_date,
            'data_fresh_ok': data_fresh_ok,
            'dark_pool': extra.get('dark_pool', False),
            'us_overnight': extra.get('us_overnight', False),
        }

        # 打印关键状态
        print()
        print("══════ 工具预检结果 ══════")
        print(f"  TdxClaw桥:      {'✅' if tdx_api_ok else '❌'}")
        print(f"  TDX SQLite:     {'✅' if tdx_sqlite_ok else '❌'}")
        print(f"  iWenCai:        {'✅' if iwencai_ok else '❌'}")
        print(f"  妙想:           {'✅' if miaoxiang_ok else '❌'}")
        print(f"  K线形态:        {'✅' if kline_ok else '❌'}")
        print(f"  gs_scorer:      {'✅' if gs_scorer_ok else '❌'}")
        print(f"  数据新鲜度:     {'✅' if data_fresh_ok else '❌'}")
        print(f"  数据日期:       {data_date}")
        if extra.get('dark_pool'):
            print(f"  暗盘脚本:       ✅")
        if extra.get('us_overnight'):
            print(f"  美股隔夜脚本:   ✅")

        return result

    def validate(self, output):
        """
        旧API校验 — 关键字段检查。

        门禁规则: 2+ critical字段失败 → Pipeline终止
        critical字段: tdx_sqlite, iwencai, data_fresh_ok
        """
        result = ValidatorResult(passed=True, stage_name=self.name)

        # 指令文件闸门: 数据验证闸门不通→终止
        if not output.get('data_gate_ok', False):
            result.add_error(
                '⛔ 数据验证闸门未通过 (data_gate.py) → 终止Pipeline',
                recoverable=False,
            )
            return result

        # 检查关键工具
        critical_tools = [
            ('tdx_sqlite', 'TDX SQLite数据库'),
            ('iwencai', 'iWenCai API'),
            ('data_fresh_ok', '数据新鲜度'),
        ]
        failed_critical = []
        for key, label in critical_tools:
            val = output.get(key, False)
            if not val:
                failed_critical.append(label)

        if failed_critical:
            # 核心工具不可用 — 严重但可恢复（如后续能恢复连接）
            msg = f'关键工具不可用: {", ".join(failed_critical)}'
            critical_count = len(failed_critical)
            if critical_count >= 2:
                result.add_error(msg, recoverable=True)
            else:
                result.add_warning(msg)

        # 检查数据日期
        data_date = output.get('data_date', '')
        if not data_date:
            result.add_warning('未获取到数据日期')

        return result
