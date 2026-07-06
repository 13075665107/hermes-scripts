#!/usr/bin/env python3
"""
Stage 5.5 — 市场微观结构（超短线核心信号）
维度：连板梯队+板块扩散+资金方向+启动阶段+结构反转

连板梯队→ladder_quality
板块梯队→diffusion (T0板块数/总量)
结构反转→GPT模型评分(采样150只, 60日K线→衰竭/突破0-1评分)
"""

import random
import math
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import CachedSQLite, progress_ok, progress_warn

DB_PATH = '/mnt/e/ai-shared-vault/stock-data/tdx_kline.db'


class MicroStructureStage(BaseStage):
    """市场微观结构分析Stage。"""

    name = 'micro_structure'
    artifact_key = 'micro_structure'

    def __init__(self):
        super().__init__()
        self.db = CachedSQLite(DB_PATH)

    # ══════════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════════

    def gather_data(self, context):
        """从context读取依赖Stage的数据。"""
        limit_up = context.get('limit_up', {})
        sector = context.get('sector', {})
        sentiment = context.get('sentiment', {})
        ready = all([
            limit_up.get('max_board_height') is not None,
            isinstance(sector.get('sectors_T0'), list),
        ])
        progress_ok(self.name, '依赖数据准备就绪' if ready else '依赖数据部分缺失')
        return {
            'ready': ready,
            'sentiment': sentiment,
            'limit_up': limit_up,
            'sector': sector,
        }

    # ══════════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════════

    def execute(self, context):
        """计算微观结构评分+市场体制判断。"""
        g = context.get('_gathered', {})
        limit_up = g.get('limit_up', {})
        sector = g.get('sector', {})
        sentiment = g.get('sentiment', {})

        # 1. 连板梯队质量
        ladder_quality, ladder_score = self._evaluate_ladder(limit_up)

        # 2. 板块扩散程度
        diffusion, diff_score = self._evaluate_diffusion(sector)

        # 3. 结构反转评分（采样分析）
        breakout_score, breakout_stage, low_potential = (
            self._evaluate_breakout()
        )

        # 4. 情绪修正
        phase = sentiment.get('phase', '震荡')
        phase_penalty = {'高潮': -1, '退潮': -3, '冰点': -2,
                         '震荡': 0, '发酵': 2}.get(phase, 0)

        # 综合评分 (0-10)
        micro_score = max(0, min(10,
            ladder_score * 3.5 +      # 梯队权重 35%
            diff_score * 2.5 +        # 扩散权重 25%
            breakout_score * 2.0 +    # 结构权重 20%
            max(phase_penalty, -2)    # 情绪修正 (±2)
        ))

        # 体制判断
        regime = self._determine_regime(micro_score, phase, breakout_stage)

        progress_ok(self.name,
                    f'score={micro_score:.1f}/10, regime={regime}, '
                    f'ladder={ladder_quality}, diff={diffusion}')

        return {
            'micro_score': round(micro_score, 1),
            'regime': regime,
            'ladder_quality': ladder_quality,
            'diffusion': diffusion,
            'breakout_stage': breakout_stage,
            'low_breakout_potential': low_potential,
        }

    # ══════════════════════════════════════════════════════
    # 维度1: 连板梯队质量
    # ══════════════════════════════════════════════════════

    def _evaluate_ladder(self, limit_up):
        """评估连板梯队健康度。"""
        max_board = limit_up.get('max_board_height', 0)
        b2 = limit_up.get('board_2_count', 0)
        b3 = limit_up.get('board_3_count', 0)
        b4p = limit_up.get('board_4plus_count', 0)
        first_board = limit_up.get('first_board_count', 0)
        blowup = limit_up.get('blowup_rate', 50)
        lu_count = limit_up.get('limit_up_count', 0)

        # 计算梯队总分
        score = 0.0

        # 连板高度 (0-2.5)
        if max_board >= 5:
            score += 2.5  # 有妖股
        elif max_board >= 3:
            score += 1.5
        elif max_board >= 2:
            score += 1.0
        else:
            score += 0.5

        # 梯队厚度 (0-2.0)
        if b4p >= 3:
            score += 2.0
        elif b4p >= 1:
            score += 1.5
        elif b3 >= 3:
            score += 1.0
        elif b2 >= 5:
            score += 0.5

        # 首板活跃度 (0-1.5)
        if first_board >= 30:
            score += 1.5
        elif first_board >= 15:
            score += 1.0
        elif first_board >= 5:
            score += 0.5

        # 炸板率修正 (-2.0 - 0)
        if blowup < 20:
            score += 0.0
        elif blowup < 35:
            score -= 0.5
        elif blowup < 50:
            score -= 1.0
        else:
            score -= 2.0

        # 涨停家数加分 (0-1.0)
        if lu_count >= 80:
            score += 1.0  # 沸腾
        elif lu_count >= 50:
            score += 0.5  # 活跃
        elif lu_count >= 30:
            score += 0.0  # 温和
        elif lu_count >= 10:
            score -= 0.5  # 冷清
        else:
            score -= 1.0  # 极寒

        # 归一化到0-1
        normalized = max(0, min(1, (score + 2) / 8))

        # 文字质量描述
        if normalized > 0.8:
            quality = '沸腾'
        elif normalized > 0.6:
            quality = '活跃'
        elif normalized > 0.4:
            quality = '温和'
        elif normalized > 0.2:
            quality = '冷清'
        else:
            quality = '极寒'

        return quality, normalized

    # ══════════════════════════════════════════════════════
    # 维度2: 板块扩散
    # ══════════════════════════════════════════════════════

    def _evaluate_diffusion(self, sector):
        """评估板块扩散程度。"""
        t0 = sector.get('sectors_T0', [])
        t1p = sector.get('sectors_T1_plus', [])
        t1 = sector.get('sectors_T1', [])

        total_t0 = len(t0) if isinstance(t0, list) else 0
        total_t1p = len(t1p) if isinstance(t1p, list) else 0
        total_t1 = len(t1) if isinstance(t1, list) else 0

        # 按T0/T1+数量评分 (0-1)
        if total_t0 >= 8:
            score = 1.0
            desc = '高(扩散)'
        elif total_t0 >= 4:
            score = 0.8
            desc = '高(集中)'
        elif total_t0 >= 2:
            score = 0.6
            desc = '中(梯队)'
        elif total_t1p >= 3:
            score = 0.4
            desc = '中(低板)'
        elif total_t1 >= 5:
            score = 0.2
            desc = '低(首板)'
        else:
            score = 0.0
            desc = '无'

        return desc, score

    # ══════════════════════════════════════════════════════
    # 维度3: 结构反转（GPT模型）
    # ══════════════════════════════════════════════════════

    def _evaluate_breakout(self):
        """
        GPT结构反转模型：位置→衰竭→突破，5维连续评分(0-1)，总分0-5。
        采样150只沪深主板股, 取60日K线分析反转信号。
        """
        progress_ok(self.name, 'GPT结构反转模型: 采样分析...')
        min_score = 5.0
        total_score = 0.0
        qualified = 0
        top_details = []

        # 取最新交易日
        latest_date = self.db.query_one(
            'SELECT MAX(trade_date) FROM daily_kline WHERE code LIKE "6%" '
            'OR code LIKE "0%"'
        )
        if not latest_date or not latest_date[0]:
            return 0.0, '不适合', []

        trade_date = latest_date[0]

        # 采样150只股票
        samples = self.db.query(
            'SELECT DISTINCT code FROM daily_kline '
            'WHERE trade_date=? AND length(code)=6 '
            'AND (code LIKE "60%" OR code LIKE "00%") '
            'AND code NOT LIKE "300%" AND code NOT LIKE "301%" '
            'AND code NOT LIKE "688%" AND code NOT LIKE "920%" '
            'ORDER BY RANDOM() LIMIT 150',
            (trade_date,),
        )

        sample_codes = [row[0] for row in samples]
        if not sample_codes:
            return 0.0, '不适合', []

        for code in sample_codes:
            score = self._score_single_stock(code)
            total_score += score
            min_score = min(min_score, score)
            if score < 0.25:
                qualified += 1
                if len(top_details) < 5:
                    top_details.append({'code': code, 'score': round(score, 3)})

        avg_score = total_score / len(sample_codes)

        # 确定突破阶段
        if avg_score < 0.25:
            breakout_stage = '非常适合(信号密集)'
        elif avg_score < 0.5:
            breakout_stage = '适合(有反转机会)'
        elif avg_score < 0.75:
            breakout_stage = '一般(零星信号)'
        else:
            breakout_stage = '不适合(无反转信号)'

        progress_ok(self.name,
                    f'结构反转: {avg_score:.3f} (采样{len(sample_codes)}只, '
                    f'TOP={qualified}只)')

        return avg_score, breakout_stage, top_details

    def _score_single_stock(self, code):
        """
        对单只股票进行5维结构反转评分(0-1)。
        维度：价格位置→成交量衰竭→突破确认→均线排列→动量背离
        """
        rows = self.db.query(
            'SELECT open,high,low,close,volume FROM daily_kline '
            'WHERE code=? ORDER BY trade_date DESC LIMIT 60',
            (code,),
        )

        if len(rows) < 20:
            return 1.0  # 数据不足→中性

        closes = [r[3] for r in rows]
        highs = [r[1] for r in rows]
        lows = [r[2] for r in rows]
        volumes = [r[4] for r in rows]

        # V1: 价格位置 (0-1, 低位=低分=好)
        recent = closes[:5]
        max60 = max(closes)
        min60 = min(closes)
        range60 = max60 - min60 if max60 != min60 else 1
        current_pos = (sum(recent) / len(recent) - min60) / range60
        v1 = max(0, min(1, current_pos))  # 0=底部, 1=顶部

        # V2: 成交量衰竭 (缩量=高分)
        vol_recent = sum(volumes[:5]) / 5
        vol_medium = sum(volumes[5:20]) / 15
        v2 = 1 - min(1, vol_recent / max(vol_medium, 1))
        v2 = max(0, min(1, v2))

        # V3: 突破确认 (最近close > MA5)
        ma5 = sum(closes[:5]) / 5
        v3 = 1.0 if closes[0] > ma5 else 0.3
        if len(rows) >= 10:
            ma10 = sum(closes[:10]) / 10
            if closes[0] > ma10:
                v3 = 1.0
            elif closes[0] > ma5:
                v3 = 0.6
            else:
                v3 = 0.2

        # V4: 均线排列 (多头=高分)
        ma20 = sum(closes[:20]) / 20 if len(closes) >= 20 else ma5
        if ma5 > ma20 and closes[0] > ma5:
            v4 = 0.8
        elif closes[0] > ma20 or ma5 > ma20:
            v4 = 0.5
        else:
            v4 = 0.2

        # V5: 动量背离 (底部放量=高分)
        # last 3 days volume vs price
        v5 = 0.5
        if len(rows) >= 5:
            p_change = (closes[0] - closes[4]) / max(closes[4], 0.01)
            v_change = (sum(volumes[:3]) / 3) / max(sum(volumes[3:5]) / 2, 1) - 1
            if p_change < -0.02 and v_change > 0.2:
                v5 = 0.2  # 价跌量增=差
            elif p_change > 0.02 and v_change < -0.2:
                v5 = 0.8  # 价涨量缩=好(缩量上涨)

        # 综合: 5维加权
        total = v1 * 0.2 + v2 * 0.2 + v3 * 0.25 + v4 * 0.2 + v5 * 0.15
        return max(0, min(1, total))

    # ══════════════════════════════════════════════════════
    # 体制判断
    # ══════════════════════════════════════════════════════

    @staticmethod
    def _determine_regime(micro_score, phase, breakout_stage):
        """综合判断市场体制。"""
        # 高分+好情绪→主升浪
        if micro_score >= 7 and phase in ('高潮', '发酵'):
            return '主升浪(重仓出击)'
        # 中高→可操作
        if micro_score >= 5 and phase not in ('退潮', '冰点'):
            return '可操作(精选龙头)'
        # 中低→试错
        if micro_score >= 3:
            return '试错(轻仓试探)'
        # 低分→观望
        return '观望(不适合出手)'

    # ══════════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════════

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        score = output.get('micro_score', 0)
        if score < 5:
            result.add_warning(
                f'短线结构弱(score={score}, regime={output.get("regime","?")})'
            )
        return result
