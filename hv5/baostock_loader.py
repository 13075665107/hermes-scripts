#!/usr/bin/env python3
"""
baostock股票名称加载器

从baostock免费API拉取全市场股票名称，缓存到本地。
用法:
    from baostock_loader import load_names_batch
    names = load_names_batch(['600519', '000001'])
    # {'600519': '贵州茅台', '000001': '平安银行'}

也可以直接运行：
    python3 baostock_loader.py
"""

import baostock as bs
from typing import Dict, List


def load_names_batch(codes: List[str]) -> Dict[str, str]:
    """
    批量查询股票名称。

    从baostock拉取全市场股票列表，匹配请求的代码。
    
    Args:
        codes: 股票代码列表，如 ['600519', '000001']

    Returns:
        {code: name} 字典，查不到的code不包含在结果中
    """
    result = {}
    code_set = set(codes)
    
    try:
        bs.login()
        rs = bs.query_stock_basic()
        
        if rs.error_code == '0':
            while rs.next():
                row = rs.get_row_data()
                if len(row) >= 2:
                    # baostock返回格式: sh.600519 → 600519
                    full_code = row[0]
                    name = row[1]
                    code = full_code.replace('sh.', '').replace('sz.', '')
                    if code in code_set:
                        result[code] = name
        
        bs.logout()
    except Exception as e:
        print(f'[baostock_loader] 查询失败: {e}')
    
    return result


if __name__ == '__main__':
    result = load_names_batch(['600519', '000001', '002050'])
    for code, name in result.items():
        print(f'{code} → {name}')
