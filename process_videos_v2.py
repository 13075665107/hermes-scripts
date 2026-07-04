#!/usr/bin/env python3
"""视频处理V2: faster-whisper + 错误重试"""
import sys, subprocess, os
from pathlib import Path

def process_v2(video_path, retries=3):
    for attempt in range(retries):
        try:
            subprocess.run(["python3", "process_video1.py", str(video_path)], check=True, timeout=600)
            return True
        except Exception as e:
            print(f"重试 {attempt+1}/{retries}: {e}")
    return False

def batch_v2(video_dir="."):
    videos = list(Path(video_dir).glob("*.mp4")) + list(Path(video_dir).glob("*.mkv"))
    ok = sum(1 for v in videos if process_v2(v))
    print(f"成功率: {ok}/{len(videos)}")

if __name__ == '__main__':
    batch_v2(sys.argv[1] if len(sys.argv) > 1 else ".")
