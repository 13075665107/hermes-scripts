#!/usr/bin/env python3
"""
迁移: 将 exit_engine 退出信号回写到 rec_history

为 rec_history 每条记录运行 exit_engine，写入 exit_level 字段。
这样聚合分析时就可以按策略×风险维度做透视。

用法:
  python3 migrate_exit_engine.py           # 仅回填缺失的
  python3 migrate_exit_engine.py --force   # 强制重算全部

注意:
  exit_engine 基于 TDX SQLite 最新K线，不是基于 rec_date 的历史快照。
  所以 exit_level 反映的是"当前持仓风险结构"而非"推荐当时的退出信号"。
  这是有意为之 — 用来评估策略在当前市场下的风险特征。
"""

import sys
import os
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from exit_engine import compute_exit

DB_PATH = '/mnt/e/CodeBuddywork/data/factorlab.db'


def _market_from_code(code: str) -> str:
    if not code:
        return 'sh'
    if code.startswith(('60', '68', '51', '11')):
        return 'sh'
    elif code.startswith(('00', '30', '15')):
        return 'sz'
    return 'sh'


def migrate_exit(force: bool = False):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # 加列
    try:
        conn.execute("ALTER TABLE rec_history ADD COLUMN exit_level TEXT DEFAULT ''")
        conn.execute("ALTER TABLE rec_history ADD COLUMN exit_trailing_stop REAL")
        conn.execute("ALTER TABLE rec_history ADD COLUMN exit_data_days INTEGER DEFAULT 0")
        print("  ✅ 已添加 exit_level / exit_trailing_stop / exit_data_days 列")
    except sqlite3.OperationalError:
        print("  . exit_* 列已存在")
    
    # 查询要处理的记录
    if force:
        rows = conn.execute("SELECT id, code, close FROM rec_history ORDER BY id").fetchall()
        print(f"  . 强制重算 {len(rows)} 条")
    else:
        rows = conn.execute(
            "SELECT id, code, close FROM rec_history WHERE exit_level IS NULL OR exit_level = '' ORDER BY id"
        ).fetchall()
        print(f"  . 待回填 {len(rows)} 条")
    
    if not rows:
        print("  . 无需回填")
        conn.close()
        return
    
    # 批处理
    updated = 0
    errors = 0
    for row in rows:
        code = row['code']
        close = row['close']
        market = _market_from_code(code)
        
        try:
            result = compute_exit(code, close, market)
            level = result.get('level', '未知')
            trailing_stop = result.get('trailing_stop')
            data_days = result.get('data_days', 0)
            
            conn.execute(
                "UPDATE rec_history SET exit_level = ?, exit_trailing_stop = ?, exit_data_days = ? WHERE id = ?",
                (level, trailing_stop, data_days, row['id'])
            )
            updated += 1
            
        except Exception as e:
            print(f"  ⚠️ {code} 计算失败: {e}")
            conn.execute(
                "UPDATE rec_history SET exit_level = '未知', exit_data_days = 0 WHERE id = ?",
                (row['id'],)
            )
            errors += 1
        
        # 每20条提交一次
        if updated % 20 == 0:
            conn.commit()
    
    conn.commit()
    conn.close()
    
    print(f"  ✅ 完成: {updated} 条回填, {errors} 条失败")


def main():
    force = '--force' in sys.argv
    print("🔄 [迁移] exit_engine 回写到 rec_history...")
    migrate_exit(force)


if __name__ == '__main__':
    main()
