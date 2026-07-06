#!/usr/bin/env python3
"""
数据验证闸门 v2 — 跑选股前必须执行，不通过不能继续。
检查内容：
0. 交易日判断（非交易日跳过桥实时查询，直接用SQLite）
1. 桥连接是否正常（交易日才检查）
2. SQLite 最新交易日数据存在
3. 数据新鲜度检查（最新交易日距今天数）
4. 桥 vs SQLite 关键指标交叉验证（交易日才做）
"""

import json, subprocess, sys, sqlite3
from datetime import datetime, date

errors = []
warnings = []

DB = '/mnt/e/ai-shared-vault/stock-data/tdx_kline.db'
BRIDGE = '/mnt/e/wsl-data/hermes/local/bin/tdx_bridge.py'
ST_CACHE_FILE = '/tmp/tdx_st_cache.json'

# ============================================================
# ST股缓存
# ============================================================
def load_st_cache():
    """从baostock拉全市场名称，缓存ST/*ST代码列表"""
    import os
    if os.path.exists(ST_CACHE_FILE):
        try:
            with open(ST_CACHE_FILE) as f:
                data = json.loads(f.read())
            age = datetime.now().timestamp() - os.path.getmtime(ST_CACHE_FILE)
            if age < 86400:  # 24小时有效
                return set(data.get('st_codes', []))
        except:
            pass
    
    st_codes = set()
    try:
        import baostock as bs
        bs.login()
        rs = bs.query_stock_basic()
        while rs.next():
            row = rs.get_row_data()
            code, name = row[0], row[1]
            if 'ST' in name or '*ST' in name:
                st_codes.add(code)
        bs.logout()
        with open(ST_CACHE_FILE, 'w') as f:
            f.write(json.dumps({"st_codes": list(st_codes), "updated": datetime.now().isoformat()}, ensure_ascii=False))
        print(f'[ST缓存] 已更新: {len(st_codes)}只ST/*ST')
    except Exception as e:
        print(f'[ST缓存] 加载失败: {e}')
    return st_codes

# 启动时加载
ST_CODES = load_st_cache()

# ============================================================
# 交易日判断
# ============================================================
def is_trading_day():
    """判断今天是否A股交易日（调用独立交易日判断脚本）"""
    import os
    trading_day_script = '/mnt/e/CodeBuddywork/scripts/is_trading_day.py'
    if os.path.exists(trading_day_script):
        try:
            r = subprocess.run(['python3', trading_day_script], capture_output=True, text=True, timeout=10)
            return '交易日' in r.stdout and '✅' in r.stdout
        except:
            pass
    # 兜底：周六日肯定不开盘
    today = date.today()
    if today.weekday() >= 5:
        return False
    # 其他情况默认认为是交易日（无法确认假期时宁可跑也不要跳过）
    return True

# ============================================================
# 桥检查（仅交易日）
# ============================================================
def check_bridge():
    try:
        r = subprocess.run(['python3', BRIDGE, 'ping'], capture_output=True, text=True, timeout=10)
        if '连通' in r.stdout:
            print('[桥] ✅ 连接正常')
            return True
        else:
            errors.append('桥连接失败')
            return False
    except Exception as e:
        errors.append(f'桥连接异常: {e}')
        return False

def check_bridge_wxd_total(query='涨停'):
    """查询桥涨停数，使用 wxd-a-all 自动翻页取全量，返回(total, codes_count)"""
    try:
        r = json.loads(subprocess.check_output(
            ['python3', BRIDGE, 'wxd-a-all', query], timeout=30))
        total = r.get('total', 0)
        codes_count = len(r.get('codes', []))
        print(f'[桥] {query}: total={total}, 实际取回代码{codes_count}只')
        if total == 0:
            errors.append(f'桥wxd-a-all "{query}" total=0，数据异常')
            return 0, 0
        if codes_count < total:
            print(f'[桥] ⚠️ 翻页上限(codes={codes_count} < total={total})，以total为准')
        return total, codes_count
    except Exception as e:
        errors.append(f'桥wxd-a-all异常({query}): {e}')
        return 0, 0

# ============================================================
# SQLite 检查（所有情况必做）
# ============================================================
def check_sqlite():
    try:
        c = sqlite3.connect(DB).cursor()
        c.execute('SELECT MAX(trade_date) FROM daily_kline')
        latest = c.fetchone()[0]
        print(f'[SQLite] 最新交易日: {latest}')
        
        # 计算数据新鲜度（日历差值，周一允许滞后到周五）
        if latest:
            today = date.today()
            latest_date = datetime.strptime(str(latest), '%Y%m%d').date()
            days_behind = (today - latest_date).days
            
            if today.weekday() >= 5 or not is_trading_day():
                print(f'[新鲜度] 今日非交易日, 最近交易日={latest}, 可用 ✅')
            else:
                # 交易日: 周一滞后≤3天(周五数据), 周二-五滞后≤1天
                max_behind = 3 if today.weekday() == 0 else 1
                if days_behind > max_behind:
                    errors.append(f'数据落后{days_behind}天（最新{latest}），交易日应≤{max_behind}天迟滞')
                else:
                    print(f'[新鲜度] 数据滞后{days_behind}天（交易日=周{today.weekday()+1}，最近交易日={latest}）✅')
        
        # 涨停数（全市场） — 用 close/prev_close 而非 close/open（一字板open=close会漏）
        c.execute("""
            SELECT COUNT(*) FROM daily_kline d1
            JOIN daily_kline d2 ON d1.code = d2.code
            WHERE d1.trade_date = ?
              AND d2.trade_date = (SELECT MAX(trade_date) FROM daily_kline WHERE trade_date < ? AND code = d1.code)
              AND d1.close >= d2.close * 1.095
        """, (latest, latest))
        limit_up_all = c.fetchone()[0]
        print(f'[SQLite] 涨停>=9.5% (全市场, close/prev_close): {limit_up_all}只')
        
        # 涨停数（主板，非ST）
        c.execute("""
            SELECT COUNT(*) FROM daily_kline d1
            JOIN daily_kline d2 ON d1.code = d2.code
            WHERE d1.trade_date = ?
              AND d2.trade_date = (SELECT MAX(trade_date) FROM daily_kline WHERE trade_date < ? AND code = d1.code)
              AND d1.close >= d2.close * 1.095
              AND (d1.code LIKE '00%' OR d1.code LIKE '60%')
        """, (latest, latest))
        limit_up_main_raw = c.fetchone()[0]
        
        # 过滤ST后的主板涨停数
        if ST_CODES and limit_up_main_raw > 0:
            # 获取具体代码再过滤
            c.execute("""
                SELECT d1.code FROM daily_kline d1
                JOIN daily_kline d2 ON d1.code = d2.code
                WHERE d1.trade_date = ?
                  AND d2.trade_date = (SELECT MAX(trade_date) FROM daily_kline WHERE trade_date < ? AND code = d1.code)
                  AND d1.close >= d2.close * 1.095
                  AND (d1.code LIKE '00%' OR d1.code LIKE '60%')
            """, (latest, latest))
            all_main = [r[0] for r in c.fetchall()]
            st_in_main = [c for c in all_main if c in ST_CODES]
            limit_up_main = len(all_main) - len(st_in_main)
            if st_in_main:
                print(f'[SQLite] 主板涨停(含ST): {limit_up_main_raw}只 → 去ST后: {limit_up_main}只 (排除{len(st_in_main)}只ST)')
            else:
                print(f'[SQLite] 涨停>=9.5% (主板非ST): {limit_up_main}只')
                limit_up_main = limit_up_main_raw
        else:
            limit_up_main = limit_up_main_raw
            print(f'[SQLite] 涨停>=9.5% (主板): {limit_up_main}只')
        
        # 总股票数
        c.execute('SELECT COUNT(*) FROM daily_kline WHERE trade_date=? AND length(code)=6', (latest,))
        total_stocks = c.fetchone()[0]
        print(f'[SQLite] 当日有数据: {total_stocks}只')
        
        return latest, limit_up_all, limit_up_main, total_stocks
    except Exception as e:
        errors.append(f'SQLite异常: {e}')
        return None, 0, 0

def cross_validate(bridge_count, sqlite_count, label='全市场'):
    """两源交叉验证：桥total vs SQLite统计"""
    if bridge_count > 0 and sqlite_count > 0:
        ratio = bridge_count / sqlite_count
        diff_pct = abs(1 - ratio) * 100
        print(f'[验证] {label}: 桥({bridge_count}) / SQLite({sqlite_count}) = {ratio:.1f}x ({diff_pct:.0f}%差异)')
        
        # 桥条件比SQLite严格涨停宽(含ST/近涨停)，允许桥>SQLite更多
        # SQLite比桥多也是正常的(某些股桥没收录)
        if ratio < 0.5:
            errors.append(f'桥{label}远少于SQLite ({ratio:.1f}x)，取数严重不全')
        elif ratio > 3.0:
            warnings.append(f'桥{label}远多于SQLite ({ratio:.1f}x)，问达涨停条件远宽于9.5%')
        elif diff_pct < 20:
            print(f'[验证] {label} ✅ 两源高度一致')
        else:
            warnings.append(f'桥/{label}差异>{diff_pct:.0f}%，桥条件≠SQLite严格涨停，属于正常范围')

if __name__ == '__main__':
    print(f'=== 数据验证闸门 v2 ===')
    print(f'时间: {datetime.now().strftime("%Y-%m-%d %H:%M")}')
    print()
    
    # 交易日判断
    trading = is_trading_day()
    if trading:
        print(f'[日历] 今日是交易日 ✅')
    else:
        print(f'[日历] 今日非交易日 ⛔（周末或节假日，使用SQLite已有数据）')
    print()
    
    # 桥检查（仅交易日才查桥实时数据）
    bridge_ok = check_bridge() if trading else True
    print()
    
    bridge_total, _ = check_bridge_wxd_total('涨停') if (bridge_ok and trading) else (0, 0)
    bridge_main, _ = check_bridge_wxd_total('涨停 主板') if (bridge_ok and trading) else (0, 0)
    if not trading:
        print('[桥] 非交易日跳过实时查询，使用SQLite数据')
    print()
    
    # SQLite检查（无论如何都做）
    sqlite_latest, sqlite_limit_all, sqlite_limit_main, sqlite_total = check_sqlite()
    print()
    
    if trading and bridge_total > 0:
        cross_validate(bridge_total, sqlite_limit_all, '全市场')
        cross_validate(bridge_main, sqlite_limit_main, '主板')
    else:
        print('[验证] 非交易日跳过桥vsSQLite交叉验证')
    print()
    
    print(f'=== 结果 ===')
    if errors:
        print(f'❌ 失败: {len(errors)}项错误')
        for e in errors:
            print(f'  - {e}')
        sys.exit(1)
    else:
        print(f'✅ 通过')
        if warnings:
            for w in warnings:
                print(f'  {w}')
        sys.exit(0)
