# Source Generated with Decompyle++
# File: baostock_loader.cpython-312.pyc (Python 3.12)

"""
baostock股票名称加载器
用法: from baostock_loader import load_names_batch
      names = load_names_batch(['600519', '000001', '002050'])
      # {'600519': '贵州茅台', '000001': '平安银行', '002050': '三花智控'}
"""
import baostock as bs

def load_names_batch(codes):
    '''批量查询股票名称，返回 {code: name}'''
    bs.login()
    result = { }
    rs = bs.query_stock_basic()
    all_names = { }
    if rs.error_code == '0' and rs.next():
        row = rs.get_row_data()
        code = row[0].replace('sh.', '').replace('sz.', '')
        all_names[code] = row[1]
        if rs.error_code == '0' and rs.next():
            continue
    for code in codes:
        if not code in all_names:
            continue
        result[code] = all_names[code]
    bs.logout()
    return result
    if None:
        pass
    bs.logout()

if __name__ == '__main__':
    print(load_names_batch([
        '600519',
        '000001',
        '002050']))
    return None
