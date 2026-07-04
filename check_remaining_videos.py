#!/usr/bin/env python3
"""检查未处理视频"""
from pathlib import Path
import sys

def check(video_dir=".", srt_dir="."):
    videos = list(Path(video_dir).glob("*.mp4")) + list(Path(video_dir).glob("*.mkv"))
    srts = {p.stem for p in Path(srt_dir).glob("*.srt")}
    remaining = [v for v in videos if v.stem not in srts]
    print(f"剩余: {len(remaining)}/{len(videos)}")
    for v in remaining: print(f"  {v.name}")

if __name__ == '__main__':
    check(sys.argv[1] if len(sys.argv) > 1 else ".", sys.argv[2] if len(sys.argv) > 2 else ".")
