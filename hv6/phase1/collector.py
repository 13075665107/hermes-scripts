# Source Generated with Decompyle++
# File: collector.cpython-312.pyc (Python 3.12)

'''
历史数据采集引擎 — Phase 1
=========================
从 Pipeline 产出的 score.json + rec_*.json 采集数据到 factorlab.db

用法:
  from phase1.collector import Collector
  c = Collector()
  c.collect()  # 自动找最新 score.json 和 rec_*.json
'''
import json
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional
from config import SCORE_JSON, REC_DIR, TDX_DB_PATH, FACTOR_KEYS, DB_PATH
from core.database import FactorLabDB
from core.schemas import RecHistoryRow

class Collector:
    '''从 Pipeline 产出采集推荐数据到 Factor Lab 数据库'''
    
    def __init__(self, score_path = None, rec_path = None, quiet = False):
        self.score_path = score_path
        self.rec_path = rec_path
        self.quiet = quiet
        self.db = FactorLabDB()

    
    def _find_latest_files(self):
        '''自动查找最新的 score.json 和 rec_*.json'''
        score_file = self.score_path
        if not score_file:
            score_file = str(SCORE_JSON)
        score_path = Path(score_file)
        if not score_path.exists():
            raise FileNotFoundError(f'''找不到 score.json: {score_path}''')
        rec_file = self.rec_path
        if not rec_file:
            rec_files = sorted(REC_DIR.glob('rec_*.json'))
            if rec_files:
                rec_file = str(rec_files[-1])
            else:
                raise FileNotFoundError(f'''找不到 rec_*.json 在 {REC_DIR}''')
        return (str(score_path), str(rec_file))

    
    def _parse_score_json(self, path):
        '''解析 score.json，提取每条记录的因子数据'''
        f = open(path)
        data = json.load(f)
        None(None, None)
        results = None.get('results', [])
        return results
        if None:
            pass
        with None:
            if not None:
                pass
        continue

    
    def _parse_rec_json(self, path):
        '''解析 rec_*.json，获取名称映射'''
        f = open(path)
        data = json.load(f)
        None(None, None)
        records = data if None(isinstance, list) else data.get('recommendations', [])
        name_map = { }
        for r in records:
            code = r.get('code', '')
            name = r.get('name', '')
            if not code:
                continue
            if not name:
                continue
            name_map[code] = name
        return name_map
        if None:
            pass
        with None:
            if not None:
                pass
        continue

    
    def _parse_macd(self, macd_str):
        '''解析 MACD 字段 (可能是字符串 "DIF:1.23 DEA:0.45 BAR:0.78" 或 dict)'''
        if isinstance(macd_str, dict):
            if not macd_str.get('DIF'):
                macd_str.get('DIF')
            if not macd_str.get('DEA'):
                macd_str.get('DEA')
            if not macd_str.get('MACD'):
                macd_str.get('MACD')
                if not macd_str.get('bar'):
                    macd_str.get('bar')
            return (macd_str.get('dif'), macd_str.get('dea'), macd_str.get('value'))
        if None(macd_str, (list, tuple)) and len(macd_str) >= 3:
            return (float(macd_str[0]), float(macd_str[1]), float(macd_str[2]))
        if None(macd_str, str):
            dif = None
            dea = None
            bar = None
            for part in macd_str.split():
                if part.startswith('DIF'):
                    dif = float(part.split(':')[1])
                elif part.startswith('DEA'):
                    dea = float(part.split(':')[1])
                elif part.startswith('BAR') or part.startswith('MACD'):
                    bar = float(part.split(':')[1])
            continue
            return (dif, dea, bar)
        return (None, None, None)
        if None:
            pass
        if (ValueError, IndexError):
            continue

    
    def _build_row(self, item, name, rank = None):
        '''从 score.json 的一条结果构建 RecHistoryRow'''
        code = item.get('code', '')
        date = item.get('date', 0)
        factors = item.get('factors', { })
        filtered_factors = { }
        for fk in FACTOR_KEYS:
            if not fk in factors:
                continue
            filtered_factors[fk] = factors[fk]
        macd_raw = item.get('MACD', '')
        (dif, dea, bar) = self._parse_macd(macd_raw)
        return bar('factors', filtered_factors = None)

    
    def collect(self):
        '''采集最新一天的Pipeline数据'''
        self.db.init()
        (score_path, rec_path) = self._find_latest_files()
        if not self.quiet:
            print('数据源:')
            print(f'''  score.json: {score_path}''')
            print(f'''  rec_*.json: {rec_path}''')
        scored = self._parse_score_json(score_path)
        name_map = self._parse_rec_json(rec_path)
        if not scored:
            print('score.json 为空，跳过采集')
            return None
        rows = []
        for i, item in enumerate(scored):
            code = item.get('code', '')
            if not code:
                continue
            name = name_map.get(code, item.get('name', code))
            row = self._build_row(item, name, rank = i + 1)
            rows.append(row)
        self.db.insert_many(rows)
        if not self.quiet:
            print(f'''\n采集完成: {len(rows)} 条记录已写入 rec_history''')
        updated = self.db.update_returns()
        if not self.quiet:
            print(f'''回填收益: {updated} 条记录已计算 T+1/T+3/T+5 收益''')
        today = int(datetime.now().strftime('%Y%m%d'))
        self.db.log_quality(check_date = today, total = len(rows), missing_t1 = len(rows) - updated, missing_t3 = len(rows) - updated, gap_days = 0, new_today = len(rows))
        if not self.quiet:
            print('数据质量日志已更新')
            return None

    
    def collect_range(self, start_date, end_date):
        '''批量回填指定范围内的历史 rec_*.json'''
        self.db.init()
        total_rows = 0
        total_updated = 0
        rec_files = sorted(REC_DIR.glob('rec_*.json'))
        for rec_file in rec_files:
            fname = rec_file.stem
            date_str = fname.replace('rec_', '')
            date_int = int(date_str)
            if date_int < start_date or date_int > end_date:
                continue
            score_path = Path('/mnt/e/CodeBuddywork/hv5/artifacts/score.json')
            if not score_path.exists():
                if not self.quiet:
                    print(f'''  [{date_int}] score.json 不存在，跳过''')
                continue
            scored = self._parse_score_json(str(score_path))
            name_map = self._parse_rec_json(str(rec_file))
            rows = []
            for i, item in enumerate(scored):
                code = item.get('code', '')
                if not code:
                    continue
                name = name_map.get(code, item.get('name', code))
                row = self._build_row(item, name, rank = i + 1)
                rows.append(row)
        if rows:
            self.db.insert_many(rows)
            total_rows += len(rows)
            updated = self.db.update_returns()
            total_updated += updated
            if not self.quiet:
                print(f'''  [{date_int}] 采集{len(rows)}条, 回填{updated}条收益''')
        continue
        print(f'''\n批量采集完成: {total_rows} 条新记录, {total_updated} 条收益回填''')
        return None
        if None:
            pass
        if ValueError:
            continue
        if None:
            pass
        if Exception:
            e = None
            if not self.quiet:
                print(f'''  [{date_int}] 错误: {e}''')
            e = None
            del e
            continue
            e = None
            del e


if __name__ == '__main__':
    c = Collector()
    c.collect()
    return None
