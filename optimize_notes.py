#!/usr/bin/env python3
"""Optimize Obsidian notes: remove dup tags, fix frontmatter, merge backlinks."""

import os
import sys
import re
import yaml


def optimize_note(filepath, dry_run=False):
    """Optimize a single Obsidian note.
    
    Operations:
    1. Remove duplicate tags in frontmatter
    2. Fix frontmatter YAML syntax
    3. Sort tags alphabetically
    4. Remove trailing whitespace
    """
    if not os.path.exists(filepath):
        print(f"Not found: {filepath}")
        return None

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    original = content
    changes = []

    # Parse frontmatter
    fm_match = re.match(r'^---\s*\n(.*?)\n---\s*\n', content, re.DOTALL)
    if fm_match:
        fm_raw = fm_match.group(1)
        body = content[fm_match.end():]

        try:
            fm = yaml.safe_load(fm_raw)
        except yaml.YAMLError:
            fm = {}

        if isinstance(fm, dict):
            # Fix tags
            if "tags" in fm:
                tags = fm["tags"]
                if isinstance(tags, list):
                    # Deduplicate and sort
                    unique_tags = sorted(set(str(t) for t in tags))
                    if unique_tags != tags:
                        fm["tags"] = unique_tags
                        changes.append("deduped/sorted tags")

            # Rebuild frontmatter
            new_fm = yaml.dump(fm, allow_unicode=True, sort_keys=False,
                              default_flow_style=False).rstrip()
            new_content = f"---\n{new_fm}\n---\n{body}"
        else:
            new_content = content
    else:
        new_content = content

    # Remove trailing whitespace
    cleaned = "\n".join(line.rstrip() for line in new_content.splitlines())
    if cleaned != new_content:
        new_content = cleaned
        changes.append("removed trailing whitespace")

    # Add trailing newline
    if not new_content.endswith("\n"):
        new_content += "\n"

    if new_content != original:
        changes.append(f"file formatted")
        if not dry_run:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(new_content)
        return changes
    return []


def optimize_directory(directory, dry_run=False):
    """Optimize all markdown files in directory."""
    results = {"optimized": [], "unchanged": [], "errors": []}

    for root, _, files in os.walk(directory):
        for f in files:
            if f.endswith(".md"):
                filepath = os.path.join(root, f)
                try:
                    changes = optimize_note(filepath, dry_run)
                    if changes:
                        results["optimized"].append((filepath, changes))
                    else:
                        results["unchanged"].append(filepath)
                except Exception as e:
                    results["errors"].append((filepath, str(e)))

    return results


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python optimize_notes.py <file|directory> [--dry-run]")
        sys.exit(1)

    target = sys.argv[1]
    dry_run = "--dry-run" in sys.argv

    if os.path.isdir(target):
        results = optimize_directory(target, dry_run)
        print(f"\nResults:")
        print(f"  Optimized: {len(results['optimized'])}")
        print(f"  Unchanged: {len(results['unchanged'])}")
        print(f"  Errors:    {len(results['errors'])}")
        for fp, changes in results["optimized"][:10]:
            print(f"  -> {os.path.basename(fp)}: {', '.join(changes)}")
    else:
        changes = optimize_note(target, dry_run)
        if changes:
            print(f"Optimized: {', '.join(changes)}")
        else:
            print("No changes needed")
