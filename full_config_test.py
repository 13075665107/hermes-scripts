#!/usr/bin/env python3
"""全量配置测试 — 检查所有路径和模块"""
import sys
from pathlib import Path
from check_home import PATHS

def test_imports():
    imports = {"yaml": False, "sqlite3": False, "json": True}
    for mod in ["yaml", "sqlite3"]:
        try: __import__(mod); imports[mod] = True
        except: pass
    return imports

if __name__ == '__main__':
    ok = sum(1 for p in PATHS.values() if Path(p).exists())
    print(f"路径: {ok}/{len(PATHS)} | 模块: {test_imports()}")
