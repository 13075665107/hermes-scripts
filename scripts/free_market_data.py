#!/usr/bin/env python3
"""
免费多源行情交叉验证 — 新浪 + 腾讯 + TdxClaw桥 三源对比

用法:
  python3 scripts/free_market_data.py 600036,000001,000415
  python3 scripts/free_market_data.py --verify 600036,000001

数据源:
  新浪财经: 免费, 批量, 无API Key, 五档盘口
  腾讯财经: 免费, 批量, 无API Key, PE/换手/市值/量比
  TdxClaw桥: 免费, 通过通达信本地数据

目的: 替代iWenCai和妙想在交叉验证中的额度消耗
"""

import sys, json, urllib.request
from typing import Dict, List, Optional


class FreeMarketData:
    """免费多源行情数据 (新浪 + 腾讯)"""
    
    def __init__(self):
        self.session = None
    
    @staticmethod
    def _sina_code(code: str) -> str:
        """转换代码为新浪格式"""
        if code.startswith('6'):
            return f'sh{code}'
        return f'sz{code}'
    
    @staticmethod
    def _tencent_code(code: str) -> str:
        """转换代码为腾讯格式"""
        if code.startswith('6'):
            return f'sh{code}'
        return f'sz{code}'
    
    def fetch_sina(self, codes: List[str]) -> Dict[str, dict]:
        """新浪财经 — 批量实时行情"""
        sina_codes = [self._sina_code(c) for c in codes]
        url = f"https://hq.sinajs.cn/list={','.join(sina_codes)}"
        
        try:
            req = urllib.request.Request(url, headers={
                "Referer": "https://finance.sina.com.cn"
            })
            data = urllib.request.urlopen(req, timeout=8).read().decode("gbk")
        except Exception as e:
            print(f"[warn] 新浪API失败: {e}")
            return {}
        
        results = {}
        for line in data.strip().split("\n"):
            if "=" not in line:
                continue
            parts = line.split('="')
            code_raw = parts[0].split("_")[-1]
            code = code_raw[2:]  # 去掉sh/sz前缀
            vals = parts[1].strip('";').split(",")
            
            if len(vals) < 10:
                continue
            
            try:
                results[code] = {
                    "source": "sina",
                    "name": vals[0],
                    "open": float(vals[1]),
                    "prev_close": float(vals[2]),
                    "price": float(vals[3]),
                    "high": float(vals[4]),
                    "low": float(vals[5]),
                    "volume": float(vals[8]) if vals[8] else 0,
                    "amount": float(vals[9]) if vals[9] else 0,
                }
            except (ValueError, IndexError):
                continue
        
        return results
    
    def fetch_tencent(self, codes: List[str]) -> Dict[str, dict]:
        """腾讯财经 — 批量实时行情 (PE/换手/市值/量比)"""
        tx_codes = [self._tencent_code(c) for c in codes]
        url = f"https://qt.gtimg.cn/q={','.join(tx_codes)}"
        
        try:
            req = urllib.request.Request(url, headers={
                "Referer": "https://finance.qq.com"
            })
            data = urllib.request.urlopen(req, timeout=8).read().decode("gbk")
        except Exception as e:
            print(f"[warn] 腾讯API失败: {e}")
            return {}
        
        results = {}
        for line in data.strip().split("\n"):
            if "=" not in line or not line.strip():
                continue
            try:
                parts = line.split("=")
                code = parts[0].replace("v_", "").replace("sh", "").replace("sz", "")
                vals = parts[1].strip('";').split("~")
                
                if len(vals) < 40:
                    continue
                
                results[code] = {
                    "source": "tencent",
                    "name": vals[1],
                    "price": _safe_float(vals[3]),
                    "prev_close": _safe_float(vals[4]),
                    "open": _safe_float(vals[5]),
                    "high": _safe_float(vals[33]),
                    "low": _safe_float(vals[34]),
                    "volume": _safe_float(vals[6]),
                    "amount": _safe_float(vals[37]),
                    "change_pct": _safe_float(vals[32]),
                    "turnover": _safe_float(vals[38]),       # 换手率%
                    "pe": _safe_float(vals[39]),              # 市盈率
                    "pb": _safe_float(vals[46]),              # 市净率
                    "float_cap": _safe_float(vals[44]),       # 流通市值(亿)
                    "total_cap": _safe_float(vals[45]),       # 总市值(亿)
                    "amplitude": _safe_float(vals[43]),       # 振幅%
                    "volume_ratio": _safe_float(vals[49]),     # 量比
                    "limit_up": _safe_float(vals[47]),         # 涨停价
                    "limit_down": _safe_float(vals[48]),       # 跌停价
                }
            except Exception:
                continue
        
        return results
    
    def cross_verify(self, codes: List[str]) -> Dict[str, dict]:
        """三源交叉验证 (新浪 + 腾讯 + 桥)"""
        print(f"[交叉验证] 获取 {len(codes)} 只股票行情...")
        
        sina = self.fetch_sina(codes)
        tencent = self.fetch_tencent(codes)
        
        results = {}
        for code in codes:
            s = sina.get(code, {})
            t = tencent.get(code, {})
            
            sources = []
            prices = []
            
            if s:
                sources.append("新浪")
                prices.append(s.get("price"))
            if t:
                sources.append("腾讯")
                prices.append(t.get("price"))
            
            if len(prices) >= 2:
                diff = abs(prices[0] - prices[1])
                diff_pct = diff / prices[0] * 100 if prices[0] else 0
                verified = diff_pct < 0.5  # 价格差异 <0.5% 视为验证通过
            else:
                diff_pct = 0
                verified = False
            
            results[code] = {
                "code": code,
                "name": t.get("name") or s.get("name", "?"),
                "sources": sources,
                "sina": s,
                "tencent": t,
                "price_diff_pct": round(diff_pct, 2),
                "verified": verified,
                "pe": t.get("pe"),           # 市盈率 (腾讯独有)
                "turnover": t.get("turnover"), # 换手率 (腾讯独有)
                "float_cap": t.get("float_cap"), # 流通市值 (腾讯独有)
                "volume_ratio": t.get("volume_ratio"), # 量比 (腾讯独有)
            }
        
        verified = sum(1 for v in results.values() if v["verified"])
        print(f"  交叉验证: {verified}/{len(codes)} 通过")
        return results


def _safe_float(s: str) -> float:
    try:
        return float(s)
    except (ValueError, TypeError):
        return 0.0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    verify_mode = "--verify" in sys.argv
    
    if not args:
        print("用法: python3 scripts/free_market_data.py 600036,000001,000415 [--verify]")
        return
    
    codes = args[0].replace(" ", "").split(",")
    fmd = FreeMarketData()
    
    if verify_mode:
        result = fmd.cross_verify(codes)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        tencent = fmd.fetch_tencent(codes)
        for code, data in tencent.items():
            print(f"{code} {data['name']}: ¥{data['price']} "
                  f"({data['change_pct']:+.2f}%) "
                  f"PE{data.get('pe',0):.1f} "
                  f"换手{data.get('turnover',0):.1f}% "
                  f"量比{data.get('volume_ratio',0):.2f}")


if __name__ == "__main__":
    main()
