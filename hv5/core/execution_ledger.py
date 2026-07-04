#!/usr/bin/env python3
"""执行账本 — 记录每次Pipeline运行的详细状态"""
import json
from pathlib import Path
from datetime import datetime


class ExecutionLedger:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def save(self, date_str, data):
        path = self.data_dir / f"ledger_{date_str}.json"
        existing = self.load(date_str) or {}
        existing.update(data)
        existing['updated_at'] = datetime.now().isoformat()
        path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding='utf-8')

    def load(self, date_str):
        path = self.data_dir / f"ledger_{date_str}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding='utf-8'))
            except Exception:
                return None
        return None
