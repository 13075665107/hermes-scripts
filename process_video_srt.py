#!/usr/bin/env python3
"""SRT file processing: merge segments, adjust timing, translate with ollama."""

import os
import sys
import re
import subprocess
from datetime import timedelta


def parse_srt(filepath):
    """Parse SRT file into list of segments."""
    if not os.path.exists(filepath):
        print(f"File not found: {filepath}")
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    segments = []
    # Match SRT blocks: index\nHH:MM:SS,mmm --> HH:MM:SS,mmm\ntext
    pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\n(.+?)(?=\n\n|\n*$)'
    for match in re.finditer(pattern, content, re.DOTALL):
        segments.append({
            "index": int(match.group(1)),
            "start": match.group(2),
            "end": match.group(3),
            "text": match.group(4).strip()
        })

    return segments


def write_srt(segments, filepath):
    """Write segments to SRT file."""
    with open(filepath, "w", encoding="utf-8") as f:
        for i, seg in enumerate(segments, 1):
            f.write(f"{i}\n")
            f.write(f"{seg['start']} --> {seg['end']}\n")
            f.write(f"{seg['text']}\n\n")


def merge_short_segments(segments, max_chars=10):
    """Merge very short segments into the next one."""
    merged = []
    buffer = None

    for seg in segments:
        if len(seg["text"]) <= max_chars and buffer is None:
            buffer = seg
        elif buffer is not None:
            # Merge buffer into current
            buffer["end"] = seg["end"]
            buffer["text"] = buffer["text"] + " " + seg["text"]
            merged.append(buffer)
            buffer = None
        else:
            merged.append(seg)

    if buffer:
        merged.append(buffer)

    return merged


def adjust_timing(segments, offset_ms=0):
    """Adjust all timestamps by offset in milliseconds."""
    def adjust_time(t_str, ms_offset):
        parts = t_str.split(",")
        h, m, s = map(int, parts[0].split(":"))
        ms = int(parts[1])
        total_ms = (h * 3600 + m * 60 + s) * 1000 + ms + ms_offset
        total_ms = max(0, total_ms)
        h2 = total_ms // 3600000
        m2 = (total_ms % 3600000) // 60000
        s2 = (total_ms % 60000) // 1000
        ms2 = total_ms % 1000
        return f"{h2:02d}:{m2:02d}:{s2:02d},{ms2:03d}"

    for seg in segments:
        seg["start"] = adjust_time(seg["start"], offset_ms)
        seg["end"] = adjust_time(seg["end"], offset_ms)

    return segments


def translate_segments(segments, target_lang="zh", model="qwen3:8b"):
    """Translate segments using ollama."""
    translated = []
    for i, seg in enumerate(segments):
        if i % 10 == 0:
            print(f"  Translating: {i+1}/{len(segments)}")

        try:
            prompt = f"Translate this to {target_lang}. Only output translation, no explanation:\n{seg['text']}"
            result = subprocess.run(
                ["ollama", "run", model, prompt],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                seg["text"] = result.stdout.strip()
        except Exception as e:
            print(f"  Translation error at segment {i+1}: {e}")

        translated.append(seg)

    return translated


def clean_srt(segments):
    """Remove empty segments and fix common issues."""
    cleaned = []
    for seg in segments:
        # Skip empty or special-character-only segments
        text = seg["text"].strip()
        if not text or text in {"♪", "♪♪", "[音乐]", "[Music]"}:
            continue
        # Merge consecutive same text
        if cleaned and cleaned[-1]["text"] == text:
            cleaned[-1]["end"] = seg["end"]
            continue
        cleaned.append(seg)
    return cleaned


def main():
    if len(sys.argv) < 2:
        print("Usage: python process_video_srt.py <command> <args>")
        print("Commands:")
        print("  merge <srt_file>        - Merge short segments")
        print("  adjust <srt_file> <ms>  - Adjust timing by milliseconds")
        print("  translate <srt_file>    - Translate to Chinese")
        print("  clean <srt_file>        - Clean empty/special segments")
        print("  info <srt_file>         - Show SRT file info")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "info":
        srt_file = sys.argv[2]
        segs = parse_srt(srt_file)
        if segs:
            print(f"File: {srt_file}")
            print(f"Segments: {len(segs)}")
            print(f"First: [{segs[0]['start']}] {segs[0]['text'][:50]}")
            print(f"Last:  [{segs[-1]['start']}] {segs[-1]['text'][:50]}")
        return

    if cmd == "merge":
        srt_file = sys.argv[2]
        max_chars = int(sys.argv[3]) if len(sys.argv) > 3 else 10
        segs = parse_srt(srt_file)
        merged = merge_short_segments(segs, max_chars)
        out = srt_file.replace(".srt", "_merged.srt")
        write_srt(merged, out)
        print(f"Merged: {len(segs)} -> {len(merged)} segments")
        print(f"Saved: {out}")

    elif cmd == "adjust":
        srt_file = sys.argv[2]
        offset = int(sys.argv[3])
        segs = parse_srt(srt_file)
        adjusted = adjust_timing(segs, offset)
        out = srt_file.replace(".srt", "_adjusted.srt")
        write_srt(adjusted, out)
        print(f"Adjusted by {offset}ms, saved: {out}")

    elif cmd == "translate":
        srt_file = sys.argv[2]
        target_lang = sys.argv[3] if len(sys.argv) > 3 else "zh"
        segs = parse_srt(srt_file)
        print(f"Translating {len(segs)} segments...")
        translated = translate_segments(segs, target_lang)
        out = srt_file.replace(".srt", f"_{target_lang}.srt")
        write_srt(translated, out)
        print(f"Saved: {out}")

    elif cmd == "clean":
        srt_file = sys.argv[2]
        segs = parse_srt(srt_file)
        cleaned = clean_srt(segs)
        out = srt_file.replace(".srt", "_cleaned.srt")
        write_srt(cleaned, out)
        print(f"Cleaned: {len(segs)} -> {len(cleaned)} segments")
        print(f"Saved: {out}")

    else:
        print(f"Unknown command: {cmd}")


if __name__ == "__main__":
    main()
