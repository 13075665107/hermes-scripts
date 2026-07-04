#!/usr/bin/env python3
"""
股票名称缓存 — 使用 baostock API 批量获取全市场股票名称并写入 stocks 表

用法:
  python3 scripts/populate_baostock.py             # 全量刷新
  python3 scripts/populate_baostock.py --missing   # 仅填充缺失名称

数据源: baostock (免费，30秒全市场7206只)
目标表: /mnt/e/ai-shared-vault/stock-data/tdx_kline.db → stocks
"""

import sys
import sqlite3
import time
from datetime import datetime

DB_PATH = "/mnt/e/ai-shared-vault/stock-data/tdx_kline.db"


def ensure_stocks_table(conn):
    """确保 stocks 表存在"""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS stocks (
            code TEXT PRIMARY KEY,
            name TEXT,
            market TEXT,
            data_count INTEGER,
            first_date TEXT,
            last_date TEXT,
            updated_at TEXT
        )
    """)
    conn.commit()


def sync_codes_from_kline(conn):
    """从 daily_kline 表同步所有股票代码到 stocks"""
    conn.execute("""
        INSERT OR IGNORE INTO stocks (code)
        SELECT DISTINCT code FROM daily_kline
        WHERE code NOT IN (SELECT code FROM stocks)
    """)
    conn.commit()
    return conn.execute("SELECT changes()").fetchone()[0]


def fetch_names_from_baostock(codes):
    """从 baostock API 批量获取股票名称"""
    try:
        import baostock as bs
    except ImportError:
        print("[warn] baostock 未安装，跳过名称获取")
        print("[info] 安装: pip install baostock")
        return {}
    
    # 登录
    lg = bs.login()
    if lg.error_code != '0':
        print(f"[error] baostock 登录失败: {lg.error_msg}")
        return {}
    
    names = {}
    batch_size = 500
    
    for i in range(0, len(codes), batch_size):
        batch = codes[i:i + batch_size]
        code_list = ",".join(batch)
        
        try:
            rs = bs.query_stock_basic(code=code_list)
            if rs.error_code == '0':
                while rs.next():
                    row = rs.get_row_data()
                    code, name = row[0], row[1]
                    names[code] = name
        except Exception as e:
            print(f"[warn] baostock 查询批次失败: {e}")
        
        time.sleep(0.1)  # 避免请求过快
    
    bs.logout()
    return names


def update_stock_names(conn, names):
    """更新 stocks 表中的股票名称"""
    updated = 0
    for code, name in names.items():
        conn.execute("UPDATE stocks SET name=? WHERE code=?", (name, code))
        updated += conn.execute("SELECT changes()").fetchone()[0]
    conn.commit()
    return updated


def update_market_field(conn):
    """根据股票代码自动填充市场字段"""
    conn.execute("""
        UPDATE stocks SET market = CASE 
            WHEN code LIKE '6%' THEN 'SH'
            WHEN code LIKE '0%' OR code LIKE '3%' OR code LIKE '2%' THEN 'SZ'
            WHEN code LIKE '4%' OR code LIKE '8%' THEN 'BJ'
            ELSE 'OTHER'
        END WHERE market IS NULL
    """)
    conn.commit()
    return conn.execute("SELECT changes()").fetchone()[0]


def update_statistics(conn):
    """更新每只股票的K线统计信息"""
    conn.execute("""
        UPDATE stocks SET 
            data_count = (SELECT COUNT(*) FROM daily_kline d WHERE d.code = stocks.code),
            first_date = (SELECT MIN(trade_date) FROM daily_kline d WHERE d.code = stocks.code),
            last_date = (SELECT MAX(trade_date) FROM daily_kline d WHERE d.code = stocks.code),
            updated_at = datetime('now', 'localtime')
        WHERE data_count IS NULL
    """)
    conn.commit()
    return conn.execute("SELECT changes()").fetchone()[0]


def get_stats(conn):
    """获取当前状态统计"""
    total = conn.execute("SELECT COUNT(*) FROM stocks").fetchone()[0]
    named = conn.execute("SELECT COUNT(*) FROM stocks WHERE name IS NOT NULL AND name != ''").fetchone()[0]
    return total, named


def main():
    print("[populate_baostock] 开始刷新股票名称缓存...")
    start_time = time.time()
    
    conn = sqlite3.connect(DB_PATH)
    
    # 1. 确保表存在
    ensure_stocks_table(conn)
    
    # 2. 同步代码
    new_codes = sync_codes_from_kline(conn)
    print(f"  [1/4] 新增股票代码: {new_codes} 只")
    
    # 3. 获取名称
    if "--missing" in sys.argv:
        rows = conn.execute("SELECT code FROM stocks WHERE name IS NULL OR name = ''").fetchall()
    else:
        rows = conn.execute("SELECT code FROM stocks").fetchall()
    
    codes = [r[0] for r in rows]
    print(f"  [2/4] 待获取名称: {len(codes)} 只")
    
    if codes:
        names = fetch_names_from_baostock(codes)
        updated = update_stock_names(conn, names)
        print(f"  [2/4] 成功更新: {updated} 只")
    else:
        print(f"  [2/4] 无需更新")
    
    # 4. 填充市场和统计
    market_updated = update_market_field(conn)
    print(f"  [3/4] 市场分类更新: {market_updated} 只")
    
    stats_updated = update_statistics(conn)
    print(f"  [4/4] K线统计更新: {stats_updated} 只")
    
    # 最终统计
    total, named = get_stats(conn)
    elapsed = time.time() - start_time
    
    print(f"\n[完成] {named}/{total} 只有名称 ({elapsed:.1f}秒)")
    
    if named < total:
        print(f"[warn] {total - named} 只股票无名称，可能baostock未覆盖")
    
    conn.close()


if __name__ == '__main__':
    main()
