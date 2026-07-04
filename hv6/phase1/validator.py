#!/usr/bin/env python3
"""Phase 1: Validate factor data"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.database import FactorLabDB


class Validator:
    def __init__(self):
        self.db = FactorLabDB()

    def run(self):
        self.db.connect()
        count = self.db.conn.execute("SELECT COUNT(*) FROM factor_records").fetchone()[0]
        distinct = self.db.conn.execute("SELECT COUNT(DISTINCT factor_name) FROM factor_records").fetchone()[0]
        print(f"[Validator] 总记录: {count} | 因子数: {distinct}")
        self.db.close()
