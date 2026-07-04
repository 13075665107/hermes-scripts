#!/usr/bin/env python3
"""批量精炼Obsidian笔���"""
from pathlib import Path
from refine_notes import refine

def refine_all(vault="/mnt/e/wsl-data/obsidian-vault/hermes-kb"):
    notes = list(Path(vault).rglob("*.md"))
    for n in notes:
        try: refine(n)
        except Exception as e: print(f"跳过 {n.name}: {e}")
    print(f"完成: {len(notes)} 篇")

if __name__ == '__main__':
    refine_all()
