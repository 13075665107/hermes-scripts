#!/usr/bin/env python3
"""智能视频处理: 跳过已有SRT, 自动检测语言"""
import sys, subprocess, os
from pathlib import Path

def smart_process(video_dir="."):
    videos = list(Path(video_dir).glob("*.mp4")) + list(Path(video_dir).glob("*.mkv"))
    skipped = 0
    for v in videos:
        srt = v.with_suffix(".srt")
        if srt.exists():
            skipped += 1; continue
        subprocess.run(["python3", "process_video1.py", str(v)])
    print(f"完成: {len(videos)-skipped} 处理, {skipped} 跳过")

if __name__ == '__main__':
    smart_process(sys.argv[1] if len(sys.argv) > 1 else ".")
