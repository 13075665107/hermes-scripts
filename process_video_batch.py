#!/usr/bin/env python3
"""多线程批量处理视频 — ThreadPool(4)"""
import sys, subprocess, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

def process_one(video_path):
    subprocess.run(["python3", "process_video1.py", str(video_path)], capture_output=True)
    return video_path.name

def batch(video_dir="."):
    videos = list(Path(video_dir).glob("*.mp4")) + list(Path(video_dir).glob("*.mkv"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, name in enumerate(pool.map(process_one, videos)):
            print(f"[{i+1}/{len(videos)}] {name}")

if __name__ == '__main__':
    batch(sys.argv[1] if len(sys.argv) > 1 else ".")
