#!/usr/bin/env python3
"""批量转录 video_list.txt 中的视频"""
import subprocess, sys
from pathlib import Path

def transcribe_all():
    videos = Path("video_list.txt").read_text().strip().split("\n")
    for v in videos:
        if not v.strip(): continue
        print(f"转录: {v}")
        subprocess.run(["python3", "batch_transcribe.py", v])
    print(f"完成 {len(videos)} 个")

if __name__ == '__main__':
    transcribe_all()
