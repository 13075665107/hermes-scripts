#!/usr/bin/env python3
"""Test ALL config paths exist, print summary."""

import os
import sys
import json

# All expected config paths
CONFIG_PATHS = [
    # Hermes configs
    ("/mnt/e/wsl-data/hermes/config.yaml", "Hermes main config"),
    ("/mnt/e/wsl-data/hermes/hermes-config.yaml", "Hermes agent config"),
    ("/mnt/e/wsl-data/obsidian-vault/hermes-kb", "Obsidian vault"),
    # Data directories
    ("/mnt/e/CodeBuddywork", "CodeBuddy work dir"),
    ("/mnt/e/wsl-data/hermes/data", "Hermes data dir"),
    # Scripts
    ("/mnt/e/CodeBuddywork/batch_transcribe_base.py", "Transcription base"),
    ("/mnt/e/CodeBuddywork/process_video_srt.py", "SRT processor"),
    # Config files
    ("/mnt/e/CodeBuddywork/videos_to_process.json", "Video process config"),
    ("/mnt/e/CodeBuddywork/video_list.txt", "Video list"),
    # Stock system
    ("/mnt/e/CodeBuddywork/stock_system.py", "Stock system"),
]


def check_paths(paths):
    """Check all paths and return results."""
    results = []
    for path, desc in paths:
        exists = os.path.exists(path)
        is_file = os.path.isfile(path) if exists else False
        is_dir = os.path.isdir(path) if exists else False
        size = os.path.getsize(path) if is_file else 0
        results.append({
            "path": path,
            "description": desc,
            "exists": exists,
            "type": "dir" if is_dir else ("file" if is_file else "missing"),
            "size": size
        })
    return results


def main():
    results = check_paths(CONFIG_PATHS)

    # Summary
    existing = [r for r in results if r["exists"]]
    missing = [r for r in results if not r["exists"]]

    print("=" * 60)
    print("CONFIG PATH CHECK")
    print("=" * 60)
    print(f"Total:  {len(results)}")
    print(f"Found:  {len(existing)}")
    print(f"Missing: {len(missing)}")

    if existing:
        print(f"\n{'='*60}")
        print("EXISTING PATHS:")
        for r in existing:
            type_str = "DIR" if r["type"] == "dir" else f"FILE ({r['size']}B)"
            print(f"  [{type_str}] {r['description']}")
            print(f"         {r['path']}")

    if missing:
        print(f"\n{'='*60}")
        print("MISSING PATHS:")
        for r in missing:
            print(f"  [MISSING] {r['description']}")
            print(f"            {r['path']}")

    print(f"\n{'='*60}")
    print(f"Summary: {len(existing)}/{len(results)} paths found")

    # Save results
    with open("config_test_results.json", "w") as f:
        json.dump(results, f, indent=2, default=str)

    return len(existing) == len(results)


if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok else 1)
