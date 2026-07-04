#!/usr/bin/env python3
"""V2笔记精炼: LLM辅助(Ollama qwen3:8b)改进质量"""
import sys, json, subprocess
from pathlib import Path

def refine_with_llm(filepath, model="qwen3:8b"):
    text = Path(filepath).read_text(encoding="utf-8")
    prompt = f"改进这篇笔记的格式和质量, 保留核心内容:\n\n{text[:2000]}"
    r = subprocess.run(["ollama", "run", model], input=prompt, capture_output=True, text=True, timeout=60)
    if r.returncode == 0 and r.stdout.strip():
        Path(filepath).write_text(r.stdout, encoding="utf-8")
        return True
    return False

def refine_all(vault="/mnt/e/wsl-data/obsidian-vault/hermes-kb", model="qwen3:8b"):
    notes = list(Path(vault).rglob("*.md"))[:10]  # 限制10篇
    ok = sum(1 for n in notes if refine_with_llm(n, model))
    print(f"LLM精炼: {ok}/{len(notes)}")

if __name__ == '__main__':
    refine_all()
