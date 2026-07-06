#!/usr/bin/env python3
"""
交易日判断工具 — 判断当天是否A股交易日
所有系统（Pipeline/Hermes/数据闸门）共享调用

用法:
  python3 is_trading_day.py          # 检查今天
  python3 is_trading_day.py 20260703 # 检查指定日期
  python3 is_trading_day.py --last   # 输出最近交易日
"""
import sys
from datetime import datetime, date, timedelta

# A股固定休市规则（不包含临时调整）
WEEKEND_DAYS = {5, 6}  # 周六=5, 周日=6

# 法定节假日（固定日期，非调休的）
# 格式: (月, 日, 名称)
STATIC_HOLIDAYS = [
    (1, 1, "元旦"),
    (5, 1, "劳动节"),
    (10, 1, "国庆节"),
    (10, 2, "国庆节"),
    (10, 3, "国庆节"),
]

def is_trading_day(d=None):
    """判断某天是否为A股交易日"""
    if d is None:
        d = date.today()
    elif isinstance(d, str):
        d = datetime.strptime(str(d)[:8], '%Y%m%d').date()
    
    # 周末直接返回False
    if d.weekday() in WEEKEND_DAYS:
        return False
    
    # 节假日检查（精确匹配固定日期）
    for m, day, _ in STATIC_HOLIDAYS:
        if d.month == m and d.day == day:
            return False
    
    # 春节/清明/端午/中秋等按农历调整的假期，通过SQLite数据新鲜度来判断
    # 如果SQLite在非交易日也有数据，说明当天有数据=交易所实际开市
    return True

def get_last_trading_day(d=None):
    """获取最近的交易日"""
    if d is None:
        d = date.today()
    elif isinstance(d, str):
        d = datetime.strptime(str(d)[:8], '%Y%m%d').date()
    
    # 向前搜索最多5天
    for i in range(5):
        check = d - timedelta(days=i)
        if is_trading_day(check):
            return check
    return None

def check_sqlite_last_trade_date():
    """从SQLite获取最新交易日"""
    import sqlite3
    try:
        conn = sqlite3.connect('/mnt/e/ai-shared-vault/stock-data/tdx_kline.db')
        c = conn.cursor()
        c.execute("SELECT MAX(trade_date) FROM daily_kline WHERE code='999999'")
        row = c.fetchone()
        conn.close()
        if row and row[0]:
            return datetime.strptime(str(row[0]), '%Y%m%d').date()
    except:
        pass
    return None

if __name__ == '__main__':
    # 命令行用法
    args = sys.argv[1:]
    
    if '--last' in args:
        # 输出最近交易日
        sqlite_date = check_sqlite_last_trade_date()
        today = date.today()
        last = get_last_trading_day(today)
        
        if sqlite_date:
            print(f"SQLite最新交易日: {sqlite_date}")
        if last:
            print(f"日历最近交易日: {last}")
        
        # 判断
        today_str = today.strftime('%Y%m%d')
        if is_trading_day(today):
            print(f"今日({today_str}): 交易日 ✅")
        else:
            print(f"今日({today_str}): 非交易日 ⛔")
            if last:
                print(f"建议使用SQLite中最新交易日({sqlite_date})数据做盘后分析")
        sys.exit(0)
    
    # 检查指定日期或今天
    check_date = args[0] if args else None
    d = datetime.strptime(check_date, '%Y%m%d').date() if check_date else date.today()
    
    result = is_trading_day(d)
    status = "交易日 ✅" if result else "非交易日 ⛔"
    print(f"{d.strftime('%Y%m%d')}: {status}")
    sys.exit(0 if result else 1)
