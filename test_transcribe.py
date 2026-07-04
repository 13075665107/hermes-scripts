#!/usr/bin/env python3
"""Generic transcription test with configurable model size."""

import subprocess
import os
import sys
import tempfile
import time


def generate_test_audio(duration=5, sample_rate=16000):
    """Generate a synthetic test audio file."""
    audio_path = tempfile.mktemp(suffix=".wav")
    subprocess.run(
        ["ffmpeg", "-f", "lavfi", "-i",
         f"aevalsrc=sin(440*2*PI*t):s={sample_rate}:d={duration}",
         "-ar", str(sample_rate), "-ac", "1", "-y", audio_path],
        capture_output=True, check=True
    )
    return audio_path


def test_transcribe(model="tiny", language="auto", duration=5):
    """Run transcription test with given parameters."""
    print(f"Configuration: model={model}, lang={language}, duration={duration}s")

    audio = generate_test_audio(duration)
    out_dir = tempfile.gettempdir()

    try:
        cmd = ["whisper", audio, "--model", model, "--output_dir", out_dir]

        if language != "auto":
            cmd.extend(["--language", language])

        print(f"Running: {' '.join(cmd)}")
        start = time.time()

        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=max(60, duration * 10))

        elapsed = time.time() - start

        # Parse output
        output_lines = result.stderr.splitlines() if result.stderr else []
        seg_count = 0
        for line in output_lines:
            if "Detected language" in line:
                print(f"  {line.strip()}")
            if "-->" in line:
                seg_count += 1

        print(f"  Time: {elapsed:.1f}s")
        print(f"  Return code: {result.returncode}")
        print(f"  Segments: {seg_count}")

        # Check for txt output
        base = os.path.splitext(os.path.basename(audio))[0]
        txt_file = os.path.join(out_dir, f"{base}.txt")
        if os.path.exists(txt_file):
            with open(txt_file) as f:
                content = f.read().strip()
            print(f"  Text output: '{content[:100]}'")
            os.remove(txt_file)

        return result.returncode == 0

    except subprocess.TimeoutExpired:
        print(f"  TIMEOUT (>{max(60, duration * 10)}s)")
        return False
    except FileNotFoundError:
        print(f"  ERROR: whisper not installed")
        return False
    finally:
        if os.path.exists(audio):
            os.remove(audio)


if __name__ == "__main__":
    model = sys.argv[1] if len(sys.argv) > 1 else "tiny"
    language = sys.argv[2] if len(sys.argv) > 2 else "auto"
    duration = int(sys.argv[3]) if len(sys.argv) > 3 else 3

    print("=" * 50)
    print("TRANSCRIPTION TEST")
    print("=" * 50)

    ok = test_transcribe(model, language, duration)

    print(f"\nResult: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)
