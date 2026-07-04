#!/usr/bin/env python3
"""Generate Obsidian daily notes from template, accepts date arg."""

import os
import sys
from datetime import datetime, timedelta

TEMPLATE = """---
date: {date}
tags: [daily]
---

# {date_zh} 日记

## 今日关注
- 

## 交易记录
- 

## 学习笔记
- 

## 待办
- [ ] 
"""


def generate_daily_note(date_str=None, vault_path=None):
    """Generate a daily note from template."""
    if date_str is None:
        date_obj = datetime.now()
    else:
        # Parse various date formats
        for fmt in ["%Y%m%d", "%Y-%m-%d", "%Y/%m/%d"]:
            try:
                date_obj = datetime.strptime(date_str, fmt)
                break
            except ValueError:
                continue
        else:
            print(f"Invalid date format: {date_str}")
            print("Use: YYYYMMDD, YYYY-MM-DD, or YYYY/MM/DD")
            return

    date_fmt = date_obj.strftime("%Y-%m-%d")
    date_zh = date_obj.strftime("%Y年%m月%d日")
    filename = f"{date_obj.strftime('%Y%m%d')}.md"

    # Determine vault path
    if vault_path is None:
        vault_path = os.path.expanduser("~/obsidian-vault/daily")

    os.makedirs(vault_path, exist_ok=True)
    filepath = os.path.join(vault_path, filename)

    # Check if exists
    if os.path.exists(filepath):
        print(f"Daily note already exists: {filepath}")
        return filepath

    content = TEMPLATE.format(date=date_fmt, date_zh=date_zh)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Created daily note: {filepath}")
    return filepath


if __name__ == "__main__":
    date_arg = sys.argv[1] if len(sys.argv) > 1 else None
    vault = sys.argv[2] if len(sys.argv) > 2 else None
    generate_daily_note(date_arg, vault)
