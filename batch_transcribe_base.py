#!/usr/bin/env python3
"""视频转录共享工具"""
import subprocess, os, json

def get_duration(video_path):
    r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", video_path], capture_output=True, text=True)
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except: return 0

def extract_audio(video_path, audio_path="temp.wav"):
    subprocess.run(["ffmpeg", "-y", "-i", video_path, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", audio_path], capture_output=True)
    return audio_path if os.path.exists(audio_path) else None
