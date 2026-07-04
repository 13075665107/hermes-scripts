#!/usr/bin/env python3
"""视频处理总控: 读取videos_to_process.json, 运行处理, 生成摘要"""
import json, subprocess, sys
from pathlib import Path
from datetime import datetime

def main():
    try:
        tasks = json.loads(Path("videos_to_process.json").read_text())
    except: tasks = []

    results = {"started": datetime.now().isoformat(), "total": len(tasks), "completed": 0, "failed": 0, "details": []}
    for task in tasks:
        try:
            subprocess.run(["python3", "process_video1.py", task.get("path", "")], check=True, timeout=600)
            results["completed"] += 1
            results["details"].append({"file": task.get("path"), "status": "ok"})
        except Exception as e:
            results["failed"] += 1
            results["details"].append({"file": task.get("path"), "status": "fail", "error": str(e)})

    results["finished"] = datetime.now().isoformat()
    Path("process_summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"完成: {results['completed']}/{results['total']}")

if __name__ == '__main__':
    main()
