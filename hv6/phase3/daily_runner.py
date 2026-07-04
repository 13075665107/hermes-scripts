#!/usr/bin/env python3
"""Phase 3: Production Scoring - Daily Runner"""
from datetime import datetime
import os
import sqlite3

class DailyRunner:
    def run(self):
        print(f"[DailyRunner] 尚未实现 — 需因子数据")
    
    def show_info(self):
        """显示系统信息"""
        from config import DB_PATH, DATA_DIR, FACTOR_KEYS
        print(f"Factor Lab H-v6")
        print(f"  DB: {DB_PATH}")
        print(f"  Data: {DATA_DIR}")
        print(f"  Factors: {len(FACTOR_KEYS)}")
        print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        if os.path.exists(DB_PATH):
            conn = sqlite3.connect(DB_PATH)
            r = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='factor_records'").fetchone()
            rec_count = conn.execute("SELECT COUNT(*) FROM factor_records").fetchone()[0] if r else 0
            conn.close()
            print(f"  Records: {rec_count}")
        else:
            print(f"  Records: 0 (DB不存在)")
