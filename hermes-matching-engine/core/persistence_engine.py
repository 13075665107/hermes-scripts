"""Persistence engine: save/load engine state to JSON or class instance snapshots."""
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, List

from .types import Order, Trade, Position


class PersistenceEngine:
    """Lightweight state serialization — default JSON, extendable to sqlite."""

    def save_state(self, engine: Any, filepath: str) -> None:
        """Serialize engine.__dict__ to JSON."""
        data = {}
        for k, v in engine.__dict__.items():
            try:
                json.dumps(v, default=str)
                data[k] = v
            except (TypeError, ValueError):
                data[k] = str(v)
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump({"saved_at": datetime.now().isoformat(), "data": data}, f, default=str, ensure_ascii=False)

    def load_state(self, filepath: str) -> dict:
        """Load state as plain dict — caller rehydrates the engine."""
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_orders(self, orders: List[Order], filepath: str) -> None:
        data = [asdict(o) for o in orders]
        for d in data:
            d["timestamp"] = d["timestamp"].isoformat()
            d["side"] = d["side"].value
            d["order_type"] = d["order_type"].value
            d["status"] = d["status"].value
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load_orders(self, filepath: str) -> List[dict]:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_positions(self, positions: List[Position], filepath: str) -> None:
        data = [asdict(p) for p in positions]
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
