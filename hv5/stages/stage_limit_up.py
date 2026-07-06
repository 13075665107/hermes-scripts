#!/usr/bin/env python3
"""
Stage 3 — 连板梯队 + 市场风格
数据源: TDX SQLite(主) — 用涨跌幅自连接计算连板高度和数量
"""

from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import CachedSQLite, progress_ok, progress_warn
from core.config import CFG


class LimitUpStage(BaseStage):
    name = 'limit_up'
    artifact_key = 'limit_up'

    # ══════════════════════════════════════════════════
    # gather_data
    # ══════════════════════════════════════════════════

    def gather_data(self, context):
        return {'ready': True}

    # ══════════════════════════════════════════════════
    # execute
    # ══════════════════════════════════════════════════

    def execute(self, context):
        db = CachedSQLite()

        # — 获取最新交易日 —
        latest = db.query_one('SELECT MAX(trade_date) FROM daily_kline')
        if not latest or not latest[0]:
            progress_warn('连板', '无历史数据')
            return self._empty_result()

        latest_date = latest[0]
        filter_sql = "(code LIKE '60%' OR code LIKE '00%')"
        excl_sql = "AND code NOT LIKE '300%' AND code NOT LIKE '301%' AND code NOT LIKE '688%' AND code NOT LIKE '920%' AND length(code)=6"

        # — 查找当天涨停股 —
        limit_up_codes = db.query(
            f"""
            SELECT DISTINCT t1.code
            FROM daily_kline t1
            INNER JOIN daily_kline t2
                ON t1.code = t2.code
                AND t2.trade_date = (
                    SELECT MAX(trade_date) FROM daily_kline
                    WHERE code = t1.code AND trade_date < t1.trade_date
                )
            WHERE t1.trade_date = ?
                AND ({filter_sql}) {excl_sql}
                AND t1.close >= t2.close * 1.098
            """,
            (latest_date,),
        )

        # — 统计连板 —
        board_counts = {2: 0, 3: 0, 4: 0, '4plus': 0}
        max_code = ''
        max_board = 0
        total_boards = 0

        for (code,) in limit_up_codes:
            prev_date = latest_date
            days = 1

            for _ in range(10):
                next_prev = db.query_one(
                    'SELECT MAX(trade_date) FROM daily_kline WHERE code=? AND trade_date<?',
                    (code, prev_date),
                )
                if not next_prev or not next_prev[0]:
                    break

                prev2 = db.query_one(
                    'SELECT MAX(trade_date) FROM daily_kline WHERE code=? AND trade_date<?',
                    (code, next_prev[0]),
                )
                if not prev2 or not prev2[0]:
                    break

                r = db.query_one(
                    """SELECT t1.close, t2.close
                       FROM daily_kline t1
                       INNER JOIN daily_kline t2
                           ON t1.code = t2.code AND t2.trade_date = ?
                       WHERE t1.code = ? AND t1.trade_date = ?
                    """,
                    (prev2[0], code, next_prev[0]),
                )
                if r and r[0] and r[1] and r[0] >= r[1] * 1.098:
                    days += 1
                    prev_date = next_prev[0]
                    continue
                break

            # 更新最高板
            if days > max_board:
                max_code = code
                max_board = days

            # 归类
            if days == 2:
                board_counts[2] += 1
            elif days == 3:
                board_counts[3] += 1
            elif days == 4:
                board_counts[4] += 1
            elif days >= 5:
                board_counts['4plus'] += 1

        # — 汇总计算 —
        total_boards = sum([
            board_counts[2], board_counts[3],
            board_counts[4], board_counts['4plus'],
        ])
        first_board_count = max(0, (total_boards - board_counts[2]
                                    - board_counts[3] - board_counts[4]
                                    - board_counts['4plus']))
        # first_board_count = total连板股以外的首板股
        # 从context获取涨停总数
        sentiment = context.get('sentiment', {})
        lu_count = sentiment.get('limit_up_count', 0)
        first_board_count = max(0, lu_count - total_boards)

        # — 梯队健康度 —
        if max_board >= 5 and board_counts[3] > 0 and board_counts[2] > 5:
            health = '健康'
        elif max_board >= 3:
            health = '断层'
        else:
            health = '断崖'

        # — 市场风格 —
        if max_board >= 5 and lu_count >= 60:
            style = '连板市'
        elif lu_count < 30 and max_board <= 2:
            style = '轮动市'
        else:
            style = '趋势市'

        progress_ok('连板', f"最高{max_board}板 {max_code} 2板{board_counts[2]} 3板{board_counts[3]} 4板+{board_counts['4plus']} 风格:{style}")
        return {
            'max_board_height': max_board,
            'max_board_code': max_code,
            'board_2_count': board_counts[2],
            'board_3_count': board_counts[3],
            'board_4plus_count': board_counts['4plus'],
            'first_board_count': first_board_count,
            'ladder_health': health,
            'market_style': style,
            'leader_broken_warning': '',
            'total_board_count': total_boards,
        }

    # ══════════════════════════════════════════════════
    # validate
    # ══════════════════════════════════════════════════

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        if output.get('max_board_height', 0) == 0:
            result.add_warning('连板数据为空 → 非交易日或最高板已断板')
        return result

    # ══════════════════════════════════════════════════
    # 内部方法
    # ══════════════════════════════════════════════════

    def _empty_result(self):
        return {
            'max_board_height': 0,
            'max_board_code': '',
            'board_2_count': 0,
            'board_3_count': 0,
            'board_4plus_count': 0,
            'first_board_count': 0,
            'ladder_health': '断崖',
            'market_style': '趋势市',
            'leader_broken_warning': '无数据',
            'total_board_count': 0,
        }
