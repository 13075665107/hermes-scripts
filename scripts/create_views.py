#!/usr/bin/env python3
"""
创建策略统计 SQLite 视图

在 factorlab.db 中创建 3 个分析视图：
  vw_strategy_stats  — 策略聚合总表
  vw_strategy_l2     — 策略 × L2 联合透视
  vw_exit_accuracy   — 退出系统有效性验证

用法:
  python3 create_views.py
"""

import sqlite3

DB_PATH = '/mnt/e/CodeBuddywork/data/factorlab.db'

VIEWS = {
    'vw_strategy_stats': """
        CREATE VIEW IF NOT EXISTS vw_strategy_stats AS
        SELECT
            strategy_tag,

            COUNT(*) as sample_size,

            ROUND(AVG(score), 1) as avg_score,
            ROUND(AVG(ma5), 2) as avg_ma5,
            ROUND(AVG(close), 2) as avg_close,

            ROUND(AVG(return_t1), 2) as avg_return_t1,
            ROUND(AVG(return_t3), 2) as avg_return_t3,
            ROUND(AVG(return_t5), 2) as avg_return_t5,

            ROUND(SUM(CASE WHEN return_t1 > 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as winrate_t1,
            ROUND(SUM(CASE WHEN return_t3 > 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as winrate_t3,
            ROUND(SUM(CASE WHEN return_t5 > 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as winrate_t5,

            ROUND(SUM(CASE WHEN exit_level = '强制' THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as forced_exit_rate,
            ROUND(SUM(CASE WHEN exit_level = '预警' THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as warning_rate,
            ROUND(SUM(CASE WHEN exit_level = '无信号' THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as safe_rate,

            ROUND(AVG(return_t3) * 
                  (SUM(CASE WHEN return_t3 > 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*)), 4) as expectancy_t3,

            ROUND(SUM(CASE WHEN l2_grade = 'G' THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 3) as l2g_ratio

        FROM rec_history
        WHERE strategy_tag IS NOT NULL AND strategy_tag != ''
        GROUP BY strategy_tag
    """,

    'vw_strategy_l2': """
        CREATE VIEW IF NOT EXISTS vw_strategy_l2 AS
        SELECT
            strategy_tag,
            l2_grade,

            COUNT(*) as n,

            ROUND(AVG(return_t3), 2) as avg_t3,
            ROUND(AVG(score), 1) as avg_score,

            ROUND(SUM(CASE WHEN return_t3 > 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as winrate,

            ROUND(SUM(CASE WHEN exit_level = '强制' THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) as forced_rate

        FROM rec_history
        WHERE strategy_tag IS NOT NULL AND strategy_tag != '' AND l2_grade IS NOT NULL
        GROUP BY strategy_tag, l2_grade
    """,

    'vw_exit_accuracy': """
        CREATE VIEW IF NOT EXISTS vw_exit_accuracy AS
        SELECT
            strategy_tag,

            COUNT(*) as sample_size,

            -- 强制退出命中回撤的正确率
            ROUND(AVG(CASE 
                WHEN exit_level = '强制' AND return_t3 < 0 THEN 1 
                ELSE 0 
            END), 4) as force_hit_bad_rate,

            -- 预警命中回撤的正确率  
            ROUND(AVG(CASE 
                WHEN exit_level = '预警' AND return_t3 < 0 THEN 1 
                ELSE 0 
            END), 4) as warn_hit_bad_rate,

            -- 无信号但亏损（漏报率）
            ROUND(AVG(CASE 
                WHEN exit_level = '无信号' AND return_t3 < 0 THEN 1 
                ELSE 0 
            END), 4) as miss_rate,

            -- 平均退出数据天数
            ROUND(AVG(exit_data_days), 0) as avg_data_days

        FROM rec_history
        WHERE strategy_tag IS NOT NULL AND strategy_tag != ''
        GROUP BY strategy_tag
    """,
}


def create_views():
    conn = sqlite3.connect(DB_PATH)
    
    for name, sql in VIEWS.items():
        conn.execute(sql)
        print(f"  ✅ 视图 {name} 已创建")
    
    conn.commit()
    conn.close()
    print("  ✅ 全部视图就绪")


def drop_views():
    conn = sqlite3.connect(DB_PATH)
    for name in VIEWS:
        conn.execute(f"DROP VIEW IF EXISTS {name}")
        print(f"  . 已删除 {name}")
    conn.commit()
    conn.close()


if __name__ == '__main__':
    import sys
    if '--drop' in sys.argv:
        drop_views()
    create_views()
