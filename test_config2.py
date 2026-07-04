#!/usr/bin/env python3
"""Alternative config test with JSON output."""

import os
import sys
import json


def scan_configs(base_dir="/mnt/e/CodeBuddywork"):
    """Scan base directory for config files and scripts."""
    results = {
        "base_dir": base_dir,
        "exists": os.path.exists(base_dir),
        "files": {},
        "stats": {"total": 0, "py": 0, "json": 0, "txt": 0, "md": 0, "other": 0}
    }

    if not os.path.exists(base_dir):
        results["error"] = "base_dir not found"
        return results

    for f in sorted(os.listdir(base_dir)):
        fpath = os.path.join(base_dir, f)
        if os.path.isfile(fpath):
            ext = os.path.splitext(f)[1]
            size = os.path.getsize(fpath)
            mtime = os.path.getmtime(fpath)

            results["files"][f] = {
                "extension": ext,
                "size_bytes": size,
                "size_kb": round(size / 1024, 2)
            }

            results["stats"]["total"] += 1
            if ext == ".py":
                results["stats"]["py"] += 1
            elif ext == ".json":
                results["stats"]["json"] += 1
            elif ext == ".txt":
                results["stats"]["txt"] += 1
            elif ext == ".md":
                results["stats"]["md"] += 1
            else:
                results["stats"]["other"] += 1

    return results


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else "/mnt/e/CodeBuddywork"
    results = scan_configs(base)

    print(json.dumps(results, indent=2, ensure_ascii=False))

    # Also save to file
    with open("config_scan_results.json", "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\nResults saved: config_scan_results.json")
    print(f"\nStats:")
    for k, v in results["stats"].items():
        print(f"  {k}: {v}")
