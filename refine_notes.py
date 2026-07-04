#!/usr/bin/env python3
"""Refine single note: improve formatting, add missing sections."""

import os
import sys
import re
import yaml

STANDARD_SECTIONS = [
    "## 核心结论",
    "## 重要数据",
    "## 详细分析",
    "## 风险提示",
    "## 参考来源"
]


def refine_note(filepath, add_missing_sections=True, fix_links=True):
    """Refine a single Obsidian note.

    Operations:
    - Add missing standard sections
    - Fix broken wiki-links
    - Normalize heading levels
    - Add frontmatter if missing
    """
    if not os.path.exists(filepath):
        print(f"Not found: {filepath}")
        return

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    original = content
    changes = []

    # Check/add frontmatter
    if not content.startswith("---"):
        title = os.path.splitext(os.path.basename(filepath))[0]
        fm = f"---\ntitle: {title}\ncreated: {get_mtime(filepath)}\n---\n\n"
        content = fm + content
        changes.append("added frontmatter")

    # Parse existing sections
    existing_headings = set()
    for match in re.finditer(r'^##\s+(.+)$', content, re.MULTILINE):
        existing_headings.add(match.group(1).strip())

    # Add missing standard sections
    if add_missing_sections:
        body_start = content.find("\n---\n") 
        if body_start > 0:
            body_start = content.find("\n", body_start + 4)
            if body_start > 0:
                body = content[body_start:]
            else:
                body = content
        else:
            body = content

        added_sections = []
        for section in STANDARD_SECTIONS:
            heading = section.replace("## ", "")
            if heading not in existing_headings:
                added_sections.append(f"\n{section}\n- \n")
        
        if added_sections:
            content = content.rstrip() + "\n" + "".join(added_sections)
            changes.append(f"added {len(added_sections)} sections")

    # Fix broken wiki-links [[...]] -> correct format
    if fix_links:
        def fix_wikilink(m):
            text = m.group(1)
            if "|" in text:
                return m.group(0)  # already has alias
            # Ensure format is clean
            return f"[[{text.strip()}]]"
        
        new_content = re.sub(r'\[\[([^\]]+)\]\]', fix_wikilink, content)
        if new_content != content:
            content = new_content
            changes.append("fixed wiki-links")

    # Fix trailing whitespace
    cleaned = "\n".join(line.rstrip() for line in content.splitlines())
    if cleaned != content:
        content = cleaned

    if content != original:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Refined: {os.path.basename(filepath)}")
        print(f"  Changes: {', '.join(changes)}")
    else:
        print(f"No changes: {os.path.basename(filepath)}")


def get_mtime(filepath):
    """Get modification time as ISO format."""
    from datetime import datetime
    ts = os.path.getmtime(filepath)
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python refine_notes.py <filepath> [--no-sections] [--no-links]")
        sys.exit(1)

    filepath = sys.argv[1]
    sections = "--no-sections" not in sys.argv
    links = "--no-links" not in sys.argv
    refine_note(filepath, add_missing_sections=sections, fix_links=links)
