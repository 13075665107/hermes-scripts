#!/usr/bin/env python3
"""Batch refine all notes in Obsidian vault, reports changes."""

import os
import sys
import json
from datetime import datetime


def find_markdown_files(directory):
    """Find all markdown files recursively."""
    md_files = []
    for root, dirs, files in os.walk(directory):
        # Skip common non-content directories
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in
                   (".obsidian", ".trash", "node_modules", "__pycache__")]
        for f in files:
            if f.endswith(".md"):
                md_files.append(os.path.join(root, f))
    return md_files


def refine_file(filepath):
    """Refine a single file. Returns (path, changes) or None."""
    if not os.path.exists(filepath):
        return None

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        original = content
        changes = []

        # Add frontmatter if missing
        if not content.startswith("---"):
            title = os.path.splitext(os.path.basename(filepath))[0]
            fm = f"---\ntitle: {title}\nrefined: {datetime.now().isoformat()}\n---\n\n"
            content = fm + content
            changes.append("added frontmatter")

        # Remove duplicated blank lines (more than 2 consecutive)
        import re
        content = re.sub(r'\n{3,}', '\n\n', content)

        # Fix trailing whitespace
        content = "\n".join(line.rstrip() for line in content.splitlines())

        # Ensure file ends with newline
        if not content.endswith("\n"):
            content += "\n"

        if content != original:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(content)
            return (filepath, changes)
        return None

    except Exception as e:
        return (filepath, [f"ERROR: {e}"])


def main():
    vault_path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
        "~/obsidian-vault/hermes-kb")
    
    # Fallback for WSL
    if not os.path.exists(vault_path):
        vault_path = "/mnt/e/wsl-data/obsidian-vault/hermes-kb"

    if not os.path.exists(vault_path):
        print(f"Vault not found: {vault_path}")
        print("Usage: python refine_all_notes.py [vault_path]")
        return

    print(f"Scanning: {vault_path}")
    md_files = find_markdown_files(vault_path)
    print(f"Found {len(md_files)} markdown files")

    results = {
        "total": len(md_files),
        "refined": 0,
        "skipped": 0,
        "errors": 0,
        "details": [],
        "timestamp": datetime.now().isoformat()
    }

    for i, filepath in enumerate(md_files, 1):
        if i % 50 == 0:
            print(f"  Progress: {i}/{len(md_files)}")

        result = refine_file(filepath)
        if result is None:
            results["skipped"] += 1
        elif "ERROR" in str(result[1]):
            results["errors"] += 1
            results["details"].append({"file": filepath, "error": str(result[1])})
        else:
            results["refined"] += 1
            results["details"].append({
                "file": filepath,
                "changes": result[1]
            })

    # Report
    print(f"\n{'='*50}")
    print(f"BATCH REFINEMENT COMPLETE")
    print(f"{'='*50}")
    print(f"Total files: {results['total']}")
    print(f"Refined:     {results['refined']}")
    print(f"Skipped:     {results['skipped']}")
    print(f"Errors:      {results['errors']}")

    # Save report
    report_path = "refinement_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nReport saved: {report_path}")

    # Show refined files
    if results["refined"] > 0:
        print(f"\nRefined files ({min(20, results['refined'])} shown):")
        for detail in results["details"][:20]:
            if "error" not in detail:
                name = os.path.basename(detail["file"])
                ch = ", ".join(detail["changes"])
                print(f"  {name}: {ch}")


if __name__ == "__main__":
    main()
