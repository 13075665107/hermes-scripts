#!/usr/bin/env python3
"""Whisper v3 性能基准测试"""
import subprocess, time, sys, tempfile, os

def benchmark(model="medium", duration=5):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}", "-ar", "16000", "-ac", "1", f.name], capture_output=True)
        t0 = time.time()
        r = subprocess.run(["whisper", f.name, "--model", model], capture_output=True, text=True)
        elapsed = time.time() - t0
        print(f"Model: {model} | Duration: {duration}s | Time: {elapsed:.1f}s | RTF: {elapsed/duration:.2f}x")
        os.unlink(f.name)

if __name__ == '__main__':
    benchmark(sys.argv[1] if len(sys.argv) > 1 else "base", int(sys.argv[2]) if len(sys.argv) > 2 else 5)
