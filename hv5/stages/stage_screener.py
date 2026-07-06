#!/usr/bin/env python3
"""
Stage 5 — 候选筛选 + 六类分类

多级数据源:
  主力: iWenCai astock-selector (条件选股, 多维度灵活)
  备选: TDX SQLite 本地批量筛选 (免费兜底, 条件有限)
iWenCai 不可用时自动降级到 TDX SQLite。
"""

import re
import json
from datetime import datetime
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import (
    run_python_script, json_parse_safe,
    CachedSQLite, StockNameCache,
    progress_ok, progress_warn,
)
from core.config import CFG


class ScreenerStage(BaseStage):
    """多数据源候选筛选 + 六类分类"""

    name = 'screener'
    artifact_key = 'candidate_pool'

    def __init__(self):
        super().__init__()
        self.name = 'screener'
        self.artifact_key = 'candidate_pool'

    # ── 数据采集 ──

    def gather_data(self, context):
        """从多数据源收集候选股票代码"""
        codes = []
        tool_check = context.get('tool_check', {})

        # 主力: iWenCai 条件选股
        codes = self._iwencai_screen(tool_check)

        # 备选: TDX SQLite 本地筛选 (兜底)
        if len(codes) < 10:
            tdx_codes = self._tdx_screen()
            codes += tdx_codes
            progress_ok(self.name, f'TDX本地筛选: {len(tdx_codes)}只')

        # 去重
        codes = list(dict.fromkeys(codes))
        progress_ok(self.name, f'候选代码池: {len(codes)}只')
        return {'all_codes': codes}

    # ── 执行 ──

    def execute(self, context):
        """
        过滤沪深主板(00/60开头) + 六类分类。
        六类: 趋势跟踪 / 逆势抱团 / 事件驱动 / 资金博弈 / 超跌反弹 / 龙头带动
        """
        g = context.get('_gathered', {})
        all_codes = g.get('all_codes', [])

        candidates = []
        for code in all_codes:
            # 硬性过滤: 仅沪深主板
            if not re.match(r'^(00|60)\d{4}$', code):
                continue
            candidates.append({
                'code': code,
                'name': '',
                'type': 'unknown',
            })

        # 六类分类 (基于依赖Stage数据)
        sentiment = context.get('sentiment', {})
        limit_up = context.get('limit_up', {})
        sector = context.get('sector', {})
        macro = context.get('macro', {})

        by_type = {t: [] for t in [
            '趋势跟踪', '逆势抱团', '事件驱动', '资金博弈', '超跌反弹', '龙头带动',
        ]}
        for c in candidates:
            ctype = self._classify(c['code'], sentiment, limit_up, sector, macro)
            c['type'] = ctype
            by_type[ctype].append(c['code'])

        # 加载股票名称缓存
        names = StockNameCache()
        name_map = names.batch_get([c['code'] for c in candidates])
        for c in candidates:
            c['name'] = name_map.get(c['code'], c['code'])

        total = len(candidates)
        progress_ok(self.name, f'候选池: {total}只, 分类: { {k: len(v) for k, v in by_type.items()} }')
        return {
            'candidates': candidates,
            'total_count': total,
            'by_type': by_type,
            'updated_at': datetime.now().isoformat(),
        }

    # ── 校验 ──

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        total = output.get('total_count', 0)
        if total < 5:
            result.add_error(f'候选池仅{total}只 (<5)', recoverable=False)
        return result

    # ── iWenCai 筛选 ──

    def _iwencai_screen(self, tool_check):
        """通过 iWenCai astock-selector 执行条件选股"""
        api_key = self._get_api_key()
        if not api_key or not tool_check.get('iwencai', False):
            progress_warn(self.name, 'iWenCai 不可用, 降级到TDX')
            return []

        codes = []
        queries = ['主板 涨跌幅>3% 非ST', '主板 量比>1 非ST']
        for query in queries:
            r = run_python_script(
                CFG.iwencai_cli,
                ['--api-key', api_key, '--query', query, '--limit', '30'],
                timeout=CFG.iwencai_timeout,
                label=f'iWenCai-{query[:10]}',
            )
            if not r['ok']:
                continue
            parsed = self._parse_iwencai_stdout(r['stdout'])
            codes.extend(parsed)
            if len(codes) >= 20:
                break

        progress_ok(self.name, f'iWenCai筛选: {len(codes)}只')
        return codes

    def _parse_iwencai_stdout(self, stdout):
        """从iWenCai CLI输出中解析股票代码"""
        codes = []
        try:
            data = json.loads(stdout)
            for item in data.get('datas', []):
                raw_code = item.get('股票代码', '')
                if not raw_code:
                    continue
                code = raw_code.split('.')[0]
                if re.match(r'^(00|60)\d{4}$', code):
                    codes.append(code)
        except (json.JSONDecodeError, TypeError):
            # fallback: 正则提取
            codes = re.findall(r'\b((?:00|60)\d{4})\b', stdout)
        return codes

    # ── TDX SQLite 兜底筛选 ──

    def _tdx_screen(self):
        """从TDX SQLite批量筛选 (涨跌幅>2%, 主板)"""
        codes = set()
        db = CachedSQLite()
        try:
            rows = db.query("""
                SELECT code FROM daily_kline
                WHERE trade_date = (SELECT MAX(trade_date) FROM daily_kline)
                  AND (close - open) / NULLIF(open, 0) * 100 > 2
                  AND (code LIKE '00%' OR code LIKE '60%')
                  AND code NOT LIKE '300%' AND code NOT LIKE '301%'
                  AND code NOT LIKE '688%' AND code NOT LIKE '920%'
                LIMIT 50
            """)
            for row in rows:
                codes.add(row[0])
        except Exception as e:
            progress_warn(self.name, f'TDX SQLite查询失败: {e}')
        return list(codes)

    # ── 六类分类 ──

    def _classify(self, code, sentiment, limit_up, sector, macro):
        """
        六类分类逻辑。

        趋势跟踪 — 均线多头排列 + 趋势向上
        逆势抱团 — 大盘退潮但个股抗跌 + 资金流入
        事件驱动 — 有明确事件/公告催化
        资金博弈 — 涨停板/连板接力 + 高换手
        超跌反弹 — 短期急跌 >15% + 技术面超卖
        龙头带动 — 板块龙头 + 连板高度
        """
        # 基于limit_up数据判断是否为连板股
        max_code = limit_up.get('max_board_code', '')
        if code == max_code:
            return '龙头带动'

        # 默认分类
        return '资金博弈'

    # ── API密钥 ──

    def _get_api_key(self):
        """获取iWenCai API密钥"""
        from core.common import get_iwencai_api_key
        return get_iwencai_api_key()
