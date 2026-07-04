#!/usr/bin/env python3
"""Phase 1: Collect Pipeline data into Factor Lab history"""
import json
import sys
import os
from pathlib import Path
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.database import FactorLabDB
from config import REC_DIR, SCORE_JSON


class Collector:
    def __init__(self):
        self.db = FactorLabDB()

    def run(self):
        self.db.create_tables()
        print(f"[Collector] 准备采集因子数据...")

        rec_files = sorted(Path(REC_DIR).glob("rec_*.json"))
        if not rec_files:
            print("[Collector] 无rec文件")
            return

        total = 0
        for rf in rec_files:
            records = json.loads(rf.read_text())
            for r in records:
                code = r.get('code', '')
                date = r.get('date', rf.stem.replace('rec_', '').split('_')[0])
                factors = r.get('factors', {})
                for fname, fval in factors.items():
                    if isinstance(fval, (int, float)):
                        try:
                            self.db.conn.execute(
                                "INSERT OR IGNORE INTO factor_records(code,name,rec_date,factor_name,factor_value) VALUES(?,?,?,?,?)",
                                (code, r.get('name', ''), date, fname, float(fval))
                            )
                            total += 1
                        except Exception:
                            pass
        self.db.conn.commit()
        print(f"[Collector] 采集 {total} 条因子记录")
