#!/usr/bin/env python3
"""Stage -1 — Data refresh: sync stock names and market data.

Runs baostock population script if needed, checks date freshness on tdx_kline.db.
"""

import subprocess
import sqlite3
import os
from datetime import datetime, timedelta
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult


class DataRefreshStage(BaseStage):
    name = "data_refresh"
    artifact_key = "data_refresh"

    def execute(self, context):
        db_path = "/mnt/e/ai-shared-vault/stock-data/tdx_kline.db"

        # Step 1: Sync stock names via baostock if DB is missing or stale
        stock_count = 0
        if not os.path.exists(db_path) or self._needs_populate(db_path):
            try:
                subprocess.run(
                    [
                        "python3",
                        "/mnt/e/CodeBuddywork/scripts/populate_baostock.py",
                        "--missing",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
            except Exception:
                pass

        # Step 2: Get stock count
        if os.path.exists(db_path):
            try:
                conn = sqlite3.connect(db_path)
                row = conn.execute("SELECT COUNT(*) FROM stocks").fetchone()
                stock_count = row[0] if row else 0
                conn.close()
            except Exception:
                stock_count = 0

        # Step 3: Check date freshness
        latest_date = ""
        fresh = False
        if os.path.exists(db_path):
            try:
                conn = sqlite3.connect(db_path)
                row = conn.execute("SELECT MAX(trade_date) FROM kline").fetchone()
                conn.close()
                if row and row[0]:
                    latest_date = str(row[0])
                    latest_dt = datetime.strptime(latest_date, "%Y%m%d")
                    today = datetime.now()
                    delta = (today - latest_dt).days
                    fresh = delta <= 1
            except Exception:
                latest_date = ""

        # Step 4: Warn if stale
        if latest_date and not fresh:
            print(f"  ⚠️ 数据日期 {latest_date} 落后 >1 天，不阻塞流程但数据可能不是最新")

        return {
            "stock_count": stock_count,
            "latest_date": latest_date,
            "fresh": fresh,
        }

    def _needs_populate(self, db_path: str) -> bool:
        """Check if stocks table needs population."""
        try:
            conn = sqlite3.connect(db_path)
            row = conn.execute("SELECT COUNT(*) FROM stocks").fetchone()
            conn.close()
            return row[0] == 0 if row else True
        except Exception:
            return True
