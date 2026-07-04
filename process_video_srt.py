#!/usr/bin/env python3
"""SRT字幕处理: 合并片段/调整时间/翻译"""
import re, sys
from pathlib import Path

def parse_srt(filepath):
    text = Path(filepath).read_text(encoding="utf-8")
    blocks = re.split(r"\n\n+", text.strip())
    return [{"index": b.split("\n")[0], "time": b.split("\n")[1], "text": "\n".join(b.split("\n")[2:])} for b in blocks if len(b.split("\n")) >= 3]

def merge_segments(srts, max_gap=2, max_chars=80):
    merged = []
    current = srts[0].copy() if srts else None
    for s in srts[1:]:
        if len(current["text"]) + len(s["text"]) <= max_chars:
            current["text"] += " " + s["text"]
            current["time"] = current["time"].split(" --> ")[0] + " --> " + s["time"].split(" --> ")[1]
        else:
            merged.append(current)
            current = s.copy()
    if current: merged.append(current)
    return merged

def translate_srt(srts, model="qwen3:8b"):
    import subprocess
    for s in srts:
        r = subprocess.run(["ollama", "run", model, f"翻译成中文: {s['text']}"], capture_output=True, text=True)
        s["zh"] = r.stdout.strip() if r.returncode == 0 else ""
    return srts

if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else None
    if p:
        srts = parse_srt(p)
        print(f"解析 {len(srts)} 段")
        merged = merge_segments(srts)
        print(f"合并后 {len(merged)} 段")
