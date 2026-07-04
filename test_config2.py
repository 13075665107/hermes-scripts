#!/usr/bin/env python3
"""配置测试V2 — JSON输出"""
import json
from pathlib import Path
from check_home import PATHS

results = {}
for name, path in PATHS.items():
    p = Path(path)
    results[name] = {"path": path, "exists": p.exists(), "type": "dir" if p.is_dir() else "file" if p.exists() else "missing"}

print(json.dumps(results, ensure_ascii=False, indent=2))
