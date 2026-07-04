#!/usr/bin/env python3
"""处理单个视频: 音频提取→whisper转录→SRT输出"""
import sys, subprocess, os
from batch_transcribe_base import extract_audio

def process(video_path):
    audio = extract_audio(video_path)
    if not audio: raise RuntimeError("音频提取失败")
    r = subprocess.run(["whisper", audio, "--model", "base", "--language", "zh", "--output_format", "srt", "--output_dir", os.path.dirname(video_path) or "."], capture_output=True, text=True)
    print(r.stdout[-200:] if r.stdout else "done")
    os.remove(audio)

if __name__ == '__main__':
    process(sys.argv[1])
