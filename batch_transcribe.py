#!/usr/bin/env python3
"""单视频转录 — whisper"""
import sys, subprocess, os
from batch_transcribe_base import extract_audio

def transcribe(video_path):
    audio = extract_audio(video_path)
    if not audio:
        print("音频提取失败"); return
    subprocess.run(["whisper", audio, "--model", "medium", "--language", "zh", "--output_format", "srt"])
    print(f"完成: {video_path}")

if __name__ == '__main__':
    transcribe(sys.argv[1] if len(sys.argv) > 1 else input("视频路径: "))
