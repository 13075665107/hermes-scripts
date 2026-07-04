#!/usr/bin/env python3
"""Artifact持久化存储 — 断点续跑支持"""
import json
import os
import time
from pathlib import Path
from datetime import datetime


class ArtifactStore:
    """管理Pipeline中间产物的JSON存储"""

    _STAGE_ORDER = [
        "tool_check", "knowledge_link", "macro", "sentiment", "limit_up",
        "sector", "micro_structure", "candidate_pool", "external_picks",
        "catalyst", "dark_pool", "cross_verify", "external", "score", "report"
    ]

    def __init__(self, base_dir):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, key, data):
        path = self.base_dir / f"{key}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        self._save_manifest()

    def load(self, key, default=None):
        path = self.base_dir / f"{key}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding='utf-8'))
            except Exception:
                return default
        return default

    def exists(self, key):
        return (self.base_dir / f"{key}.json").exists()

    def list_artifacts(self):
        result = {}
        for f in sorted(self.base_dir.glob("*.json")):
            key = f.stem
            if key == "manifest":
                continue
            result[key] = {"size": f.stat().st_size, "mtime": f.stat().st_mtime}
        return result

    def get_completed_stages(self):
        return [k for k in self._STAGE_ORDER if self.exists(k)]

    def get_next_stage(self):
        completed = self.get_completed_stages()
        for s in self._STAGE_ORDER:
            if s not in completed:
                return s
        return None

    def _save_manifest(self):
        artifacts = self.list_artifacts()
        manifest = {
            "updated": datetime.now().isoformat(),
            "artifacts": {k: v for k, v in artifacts.items()}
        }
        (self.base_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8'
        )
