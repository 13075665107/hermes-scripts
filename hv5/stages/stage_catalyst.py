#!/usr/bin/env python3
"""
Stage 6 — 催化剂评分 (catalyst.json)

数据源: 妙想 mx-finance-search (新闻搜索) + 板块数据 + 连板高度
输出: catalyst_scores dict (每只股票 0-15 分)

评分维度:
  - 板块联动: T0板块+4, T+1板块+2
  - 催化剂关键词匹配: 政策/事件类(5-3分), 关注/调研类(2-1分)
  - 连板效应: 板高≥2 +3
  总分范围 0-15。
"""

import re
import json
from datetime import datetime
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import run_python_script, progress_ok, progress_warn
from core.config import CFG


class CatalystStage(BaseStage):
    """催化剂评分: 新闻关键词 + 板块联动 + 连板效应"""

    name = 'catalyst'
    artifact_key = 'catalyst'

    def __init__(self):
        super().__init__()
        self.name = 'catalyst'
        self.artifact_key = 'catalyst'

    # ── 数据采集 ──

    def gather_data(self, context):
        """从候选池读取股票列表"""
        pool = context.get('candidate_pool', {})
        candidates = pool.get('candidates', [])
        codes = [c['code'] for c in candidates if isinstance(c, dict)]
        progress_ok(self.name, f'读取候选池: {len(codes)}只')
        return {'codes': codes}

    # ── 执行 ──

    def execute(self, context):
        """
        搜索新闻 → 提取催化剂 → 逐只评分。
        """
        g = context.get('_gathered', {})
        codes = g.get('codes', [])

        if not codes:
            return {
                'catalyst_scores': {},
                'updated_at': datetime.now().isoformat(),
            }

        # 1. 搜索新闻
        news_text = self._search_news()
        progress_ok(self.name, f'新闻搜索完成: {len(news_text)}字符')

        # 2. 提取催化剂关键词
        catalysts = self._extract_catalysts(news_text)
        if catalysts:
            progress_ok(self.name, f'催化剂关键词: {len(catalysts)}个')

        # 3. 获取板块数据
        sector = context.get('sector', {})
        t0_names = [s.get('name', '') for s in sector.get('sectors_T0', []) if isinstance(s, dict)]
        t1_names = [s.get('name', '') for s in sector.get('sectors_T1_plus', []) if isinstance(s, dict)]
        t1_names += [s.get('name', '') for s in sector.get('sectors_T1', []) if isinstance(s, dict)]

        # 4. 逐只评分
        scores = {}
        for code in codes:
            score, details = self._score_stock(
                code, catalysts, t0_names, t1_names, context,
            )
            scores[code] = {'score': score, 'details': details}

        non_zero = sum(1 for v in scores.values() if v['score'] > 0)
        progress_ok(self.name, f'催化剂评分: {non_zero}/{len(scores)}只有催化事件')

        return {
            'catalyst_scores': scores,
            'updated_at': datetime.now().isoformat(),
        }

    # ── 校验 ──

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        scores = output.get('catalyst_scores', {})
        non_zero = sum(1 for v in scores.values() if isinstance(v, dict) and v.get('score', 0) > 0)
        if non_zero == 0:
            result.add_warning('所有催化剂评分为0（无匹配催化事件）')
        return result

    # ── 新闻搜索 ──

    def _search_news(self):
        """
        搜索今日A股要闻、政策催化、业绩预增。
        使用妙想 mx-finance-search。
        """
        queries = [
            'A股 政策 催化 行业利好 涨价',
            'A股 业绩预增 公告 半年报 大涨',
            'A股 板块 热点 涨停 主力 资金',
        ]
        all_text = ''
        for q in queries:
            try:
                r = run_python_script(
                    CFG.mx_finance, [q],
                    timeout=20, label=f'妙想-{q[:8]}',
                )
                if r['ok']:
                    all_text += r['stdout'][:2000] + '\n'
            except Exception as e:
                progress_warn(self.name, f'妙想搜索失败({q[:8]}): {e}')
                continue
        return all_text

    # ── 关键词提取 ──

    def _extract_catalysts(self, news_text):
        """
        从新闻文本中提取催化剂关键词及分值。

        评分体系:
          5分: 国务院/证监会/发改委/重大政策/产业规划
          4分: 行业政策/超预期/业绩预增/业绩大增
          3分: 涨价/提价/龙虎榜/大资金/机构买入
          2分: 机构调研/北向资金
          1分: 关注/利好/突破/增长
        """
        if not news_text:
            return {}

        policy_kw = {
            5: ['国务院', '证监会', '发改委', '八部门', '重大政策', '产业规划'],
            4: ['行业政策', '超预期', '业绩预增', '预增200%', '净利增', '业绩大增'],
            3: ['涨价', '提价', '龙虎榜', '大资金', '机构买入'],
            2: ['机构调研', '券商调研', '密集调研', '北向资金'],
            1: ['关注', '利好', '突破', '增长'],
        }

        catalysts = {}
        for score, keywords in policy_kw.items():
            for kw in keywords:
                if kw not in news_text:
                    continue
                count = news_text.count(kw)
                catalysts[kw] = {
                    'score': score,
                    'count': count,
                    'type': '政策/事件' if score >= 3 else '关注/调研',
                }
        return catalysts

    # ── 单只股票评分 ──

    def _score_stock(self, code, catalysts, t0_names, t1_names, context):
        """
        为单只股票计算催化剂得分 (0-15)。

        加分项:
          - 所属T0板块: +4
          - 所属T+1板块: +2
          - 板块名称匹配催化剂关键词(≥3分): +关键词分数
          - 连板高度≥2: +3
        上限15分。
        """
        score = 0
        details = []

        # 外部数据 (如有)
        external = context.get('external', {})
        external_data = external.get('external_data', {}) if isinstance(external, dict) else {}
        stock_data = external_data.get(code, {}) if isinstance(external_data, dict) else {}

        # 板块联动加分
        for t0 in t0_names:
            if t0 and len(t0) > 1:
                score += 4
                details.append({'source': 'T0板块', 'keyword': t0, 'points': 4})
        for t1 in t1_names:
            if t1 and len(t1) > 1:
                score += 2
                details.append({'source': 'T+1板块', 'keyword': t1, 'points': 2})

        # 催化剂关键词匹配 (仅≥3分的关键词)
        all_sectors = list(set(t0_names + t1_names))
        for kw, info in catalysts.items():
            if info['score'] >= 3:
                # 检查板块名称是否包含该关键词
                for sector_name in all_sectors:
                    if kw in sector_name:
                        score += info['score']
                        details.append({'source': '催化剂', 'keyword': kw, 'points': info['score']})
                        break

        # 连板效应加分
        limit_up = context.get('limit_up', {})
        board_h = limit_up.get('max_board_height', 0) if isinstance(limit_up, dict) else 0
        if isinstance(board_h, (int, float)) and board_h >= 2:
            score += 3
            details.append({'source': '连板效应', 'keyword': '板高≥2', 'points': 3})

        return min(score, 15), details[:5]
