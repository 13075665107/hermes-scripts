"""Snapshot engine: periodic full-state snapshots for recovery."""
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional


class SnapshotEngine:
    """Takes and restores engine snapshots, with automatic old-snapshot pruning."""

    def __init__(self, snapshot_dir: str = "./snapshots"):
        self._dir = Path(snapshot_dir)
        self._dir.mkdir(parents=True, exist_ok=True)

    def take_snapshot(self, engine: Any) -> str:
        """Serialize engine state to a timestamped JSON file, return the path."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = self._dir / f"snapshot_{ts}.json"
        state = {}
        for k, v in engine.__dict__.items():
            try:
                json.dumps(v, default=str)
                state[k] = v
            except (TypeError, ValueError):
                state[k] = str(v)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump({"timestamp": ts, "state": state}, f, default=str, ensure_ascii=False)
        return str(filepath)

    def restore_snapshot(self, filename: Optional[str] = None) -> dict:
        """Restore the latest (or named) snapshot, returning the raw state dict."""
        if filename:
            path = self._dir / filename
        else:
            files = sorted(self._dir.glob("snapshot_*.json"), reverse=True)
            if not files:
                return {}
            path = files[0]
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def list_snapshots(self) -> List[str]:
        return sorted(
            [f.name for f in self._dir.glob("snapshot_*.json")],
            reverse=True,
        )

    def delete_old_snapshots(self, max_age_days: int = 7) -> int:
        cutoff = datetime.now() - timedelta(days=max_age_days)
        deleted = 0
        for f in self._dir.glob("snapshot_*.json"):
            try:
                ts_str = f.stem.replace("snapshot_", "")
                ts = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                if ts < cutoff:
                    os.remove(f)
                    deleted += 1
            except ValueError:
                pass
        return deleted
