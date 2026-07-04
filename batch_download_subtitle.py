#!/usr/bin/env python3
"""使用 yt-dlp 下载视频字幕"""
import sys, subprocess, os, glob

def download_subtitles(video_dir="."):
    videos = glob.glob(os.path.join(video_dir, "*.mp4")) + glob.glob(os.path.join(video_dir, "*.mkv"))
    for v in videos:
        subprocess.run(["yt-dlp", "--write-subs", "--skip-download", v])
    print(f"处理 {len(videos)} 个视频")

if __name__ == '__main__':
    download_subtitles(sys.argv[1] if len(sys.argv) > 1 else ".")
