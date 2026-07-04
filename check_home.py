#!/usr/bin/env python3
"""检查 Hermes 系统目录和路径是否正确"""
import sys
from pathlib import Path

PATHS = {
    "工作区": "/mnt/e/CodeBuddywork",
    "Hermes": "/mnt/e/wsl-data/hermes",
    "Obsidian": "/mnt/e/wsl-data/obsidian-vault/hermes-kb",
    "TDX数据库": "/mnt/e/ai-shared-vault/stock-data/tdx_kline.db",
    "日志": "/mnt/e/CodeBuddywork/logs",
    "Pipeline": "/mnt/e/CodeBuddywork/hv5/pipeline.py",
    "Factor Lab": "/mnt/e/CodeBuddywork/hv6/cli.py",
    "桥": "/mnt/e/wsl-data/hermes/local/bin/tdx_bridge.py",
    "指令库": "/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/10-指令库",
    "选股报告": "/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告",
}

def main():
    ok = 0
    fail = 0
    for name, path in PATHS.items():
        p = Path(path)
        exists = p.exists()
        if exists:
            ok += 1
            print(f"  ✅ {name}: {path}")
        else:
            fail += 1
            print(f"  ❌ {name}: {path}")
    
    print(f"\n结果: {ok} 正常 / {fail} 缺失")
    sys.exit(1 if fail > 0 else 0)

if __name__ == '__main__':
    main()
