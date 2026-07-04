#!/usr/bin/env python3
"""Factor Lab Database"""
import sqlite3
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH


class FactorLabDB:
    def __init__(self, db_path=None):
        self.db_path = db_path or DB_PATH
        self.conn = None

    def connect(self):
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        return self.conn

    def close(self):
        if self.conn:
            self.conn.close()

    def create_tables(self):
        c = self.connect()
        c.executescript("""
            CREATE TABLE IF NOT EXISTS factor_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT, name TEXT, rec_date TEXT,
                factor_name TEXT, factor_value REAL,
                UNIQUE(code, rec_date, factor_name)
            );
            CREATE TABLE IF NOT EXISTS winrate_cache (
                factor_name TEXT, threshold REAL, horizon TEXT,
                total INTEGER, wins INTEGER, winrate REAL,
                PRIMARY KEY (factor_name, threshold, horizon)
            );
        """)
        c.commit()
