#!/usr/bin/env python3
"""精炼单篇笔记: 改进格式/补全章节"""
import sys
from pathlib import Path

REQUIRED_SECTIONS = ["## 概述", "## 分析", "## 结论"]

def refine(filepath):
    text = Path(filepath).read_text(encoding="utf-8")
    lines = text.split("\n")
    # 补全缺失章节
    for section in REQUIRED_SECTIONS:
        if section not in text:
            lines.append(f"\n{section}\n")
    Path(filepath).write_text("\n".join(lines), encoding="utf-8")
    return f"精炼: {filepath}"

if __name__ == '__main__':
    print(refine(sys.argv[1]) if len(sys.argv) > 1 else "用法: refine_notes.py <文件路径>")
