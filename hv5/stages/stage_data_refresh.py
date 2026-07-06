#!/usr/bin/env python3
"""
Stage -1 — 数据刷新 (Data Refresh)

每次Pipeline运行前自动执行：
  1. stocks表名称从baostock更新（新上市/改名股票）
  2. stocks表market/统计字段回填
  3. 零依赖桥，全部本地/免费API
"""

import sqlite3
import time
from datetime import datetime
from pathlib import Path
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult

# 数据库路径
DB = '/mnt/e/ai-shared-vault/stock-data/tdx_kline.db'
BAOSTOCK_RETRIES = 2
BAOSTOCK_RETRY_DELAY = 3


class DataRefreshStage(BaseStage):
    name = "data_refresh"
    artifact_key = "data_refresh"

    def __init__(self):
        super().__init__()
        self.name = "data_refresh"
        self.artifact_key = "data_refresh"

    # ── baostock操作 ──────────────────────────────

    def _baostock_login(self) -> bool:
        """登录baostock（含重试）"""
        for attempt in range(BAOSTOCK_RETRIES):
            try:
                import baostock as bs
                lg = bs.login()
                if lg.error_code == '0':
                    return True
                print(f"  ⚠️ [baostock] 登录失败({attempt+1}): {lg.error_msg}")
            except ImportError:
                print("  ❌ [baostock] 未安装baostock库")
                return False
            except Exception as e:
                print(f"  ⚠️ [baostock] 异常({attempt+1}): {e}")
            if attempt < BAOSTOCK_RETRIES - 1:
                time.sleep(BAOSTOCK_RETRY_DELAY)
        return False

    def _baostock_logout(self):
        """登出baostock"""
        try:
            import baostock as bs
            bs.logout()
        except Exception:
            pass

    def _fetch_all_stocks(self) -> list:
        """
        从baostock获取全市场股票列表。

        Returns:
            [{'code': '000001', 'market': 'SZ', 'name': '平安银行'}, ...]
        """
        import baostock as bs
        # 用当天或最近交易日查询
        today = datetime.now().strftime('%Y-%m-%d')
        rs = bs.query_all_stock(today)
        data = rs.get_data()

        stocks = []
        for _, row in data.iterrows():
            raw_code = row['code']
            code_name = row['code_name']
            trade_status = row['tradeStatus']

            # 只处理A股（沪深主板）
            # sh.600xxx, sh.601xxx, sh.603xxx, sh.605xxx
            # sz.000xxx, sz.001xxx, sz.002xxx
            if not raw_code.startswith(('sh.', 'sz.')):
                continue
            market = 'SH' if raw_code.startswith('sh.') else 'SZ'
            code = raw_code[3:]  # 去掉 "sh." / "sz." 前缀

            # 只保留沪深主板
            if market == 'SH' and not code.startswith(('600', '601', '603', '605')):
                continue
            if market == 'SZ':
                # 去掉创业板 300/301, 保留主板 000/001/002
                if code.startswith(('300', '301')):
                    continue

            stocks.append({
                'code': code,
                'market': market,
                'name': code_name,
                'status': trade_status,
            })

        return stocks

    def _refresh_stocks_table(self, stocks: list) -> dict:
        """
        刷新SQLite stocks表。

        策略：
        - 已存在的股票 → 更新 name/market/updated_at
        - 新股票 → INSERT
        - 不存在的旧股票 → 不动（可能是停牌退市，保留记录）
        """
        conn = sqlite3.connect(DB)
        cursor = conn.cursor()

        # 获取已有code集合
        existing = set()
        for row in cursor.execute('SELECT code FROM stocks').fetchall():
            existing.add(row[0])

        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        updated = 0
        inserted = 0

        for s in stocks:
            code = s['code']
            if code in existing:
                cursor.execute(
                    'UPDATE stocks SET name=?, market=?, updated_at=? WHERE code=?',
                    (s['name'], s['market'], now_str, code),
                )
                if cursor.rowcount > 0:
                    updated += 1
            else:
                cursor.execute(
                    'INSERT INTO stocks (code, market, name, updated_at) VALUES (?, ?, ?, ?)',
                    (code, s['market'], s['name'], now_str),
                )
                inserted += 1

        conn.commit()
        conn.close()
        return {'updated': updated, 'inserted': inserted}

    def _update_data_stats(self) -> dict:
        """更新stocks表中每只股票的数据统计字段"""
        conn = sqlite3.connect(DB)
        cursor = conn.cursor()

        # 获取所有股票code
        codes = [row[0] for row in cursor.execute(
            'SELECT code FROM stocks ORDER BY code'
        ).fetchall()]

        updated_count = 0
        for code in codes:
            row = cursor.execute(
                'SELECT MIN(trade_date), MAX(trade_date), COUNT(*) '
                'FROM kline_daily WHERE code=?',
                (code,),
            ).fetchone()
            if row and row[0]:
                cursor.execute(
                    'UPDATE stocks SET first_date=?, last_date=?, data_count=? WHERE code=?',
                    (row[0], row[1], row[2], code),
                )
                updated_count += 1

        conn.commit()
        conn.close()
        print(f"  [数据统计] 更新 {updated_count} 只股票统计")
        return {'data_stats_updated': updated_count}

    # ── 生命周期 ──────────────────────────────────

    def gather_data(self, context):
        print("══════ Stage -1: 数据刷新 ══════")
        print()

        # 步骤1: baostock获取全市场股票
        print("  [baostock] 登录并拉取股票列表...")
        if not self._baostock_login():
            print("  ❌ [baostock] 登录失败，跳过刷新")
            return {'baostock_ok': False, 'stocks': [], 'error': 'baostock_login_failed'}

        stocks = self._fetch_all_stocks()
        self._baostock_logout()
        print(f"  [baostock] 获取 {len(stocks)} 只沪深A股")

        return {
            'baostock_ok': True,
            'stocks': stocks,
        }

    def execute(self, context):
        g = context.get('_gathered', {})
        baostock_ok = g.get('baostock_ok', False)
        stocks = g.get('stocks', [])

        if not baostock_ok or not stocks:
            print("  ⚠️ [数据刷新] baostock数据不可用，跳过刷新")
            return {
                'refreshed': False,
                'updated': 0,
                'inserted': 0,
                'reason': 'baostock_unavailable',
            }

        # 步骤2: 刷新stocks表
        print("  [刷新] 更新stocks表...")
        stats = self._refresh_stocks_table(stocks)
        print(f"  [刷新] 更新 {stats['updated']} 只, 新增 {stats['inserted']} 只")

        # 步骤3: 更新数据统计
        data_stats = self._update_data_stats()

        total_before = 0
        total_after = 0
        conn = sqlite3.connect(DB)
        try:
            total_before = conn.execute('SELECT COUNT(*) FROM stocks').fetchone()[0]
            total_after = total_before + stats['inserted']
        except Exception:
            pass
        conn.close()

        return {
            'refreshed': True,
            'baostock_ok': True,
            'stocks_before': total_before,
            'stocks_after': total_after,
            'updated': stats['updated'],
            'inserted': stats['inserted'],
            'data_stats_updated': data_stats.get('data_stats_updated', 0),
            'delta_inserted': stats['inserted'],
        }

    def validate(self, output):
        """旧API校验 — 数据刷新结果验证"""
        result = ValidatorResult(passed=True, stage_name=self.name)

        refreshed = output.get('refreshed', False)
        if not refreshed:
            reason = output.get('reason', '未知')
            result.add_warning(f'数据刷新跳过: {reason}')
        else:
            inserted = output.get('inserted', 0)
            updated = output.get('updated', 0)
            print(f"  ✅ 数据刷新: 更新{updated}只, 新增{inserted}只")

        return result
