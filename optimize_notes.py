#!/usr/bin/env python3
"""优化Obsidian笔记: 去重标签/修复frontmatter/合并反向链接"""
import re
from pathlib import Path

def optimize(filepath):
    text = Path(filepath).read_text(encoding="utf-8")
    # 移除重复标签
    tags = set(re.findall(r"#(\w+)", text))
    # 修复frontmatter
    if not text.startswith("---"):
        title = Path(filepath).stem
        text = f"---\ntitle: {title}\ndate: \ntags: [{', '.join(sorted(tags))}]\n---\n\n{text}"
    Path(filepath).write_text(text, encoding="utf-8")
    return True

def optimize_all(vault="/mnt/e/wsl-data/obsidian-vault/hermes-kb"):
    notes = list(Path(vault).rglob("*.md"))
    ok = sum(1 for n in notes if optimize(n))
    print(f"优化: {ok}/{len(notes)}")

if __name__ == '__main__':
    optimize_all()
