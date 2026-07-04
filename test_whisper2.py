#!/usr/bin/env python3
"""测试whisper模型加载和基础转录"""
import subprocess, sys, tempfile, os

def test_whisper(model="base"):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-ar", "16000", "-ac", "1", f.name], capture_output=True)
        r = subprocess.run(["whisper", f.name, "--model", model, "--language", "zh"], capture_output=True, text=True)
        print(f"Model: {model} | Exit: {r.returncode}")
        os.unlink(f.name)

if __name__ == '__main__':
    test_whisper(sys.argv[1] if len(sys.argv) > 1 else "base")
