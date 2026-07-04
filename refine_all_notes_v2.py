#!/usr/bin/env python3
"""V2: LLM-assisted note refinement using ollama qwen3:8b."""

import os
import sys
import json
import subprocess
import tempfile
from datetime import datetime

OLLAMA_MODEL = "qwen3:8b"

PROMPT_TEMPLATE = """你是一个笔记优化助手。请优化以下Obsidian笔记：

规则：
1. 提炼核心结论到开头
2. 修正格式问题（重复标签、多余空行）
3. 补充缺失的标准章节（核心结论/重要数据/详细分析/风险提示/参考来源）
4. 修正wiki链接格式 [[xxx]]
5. 保持原有内容不变，只做格式优化

原始笔记：
---
{content}
---

只输出优化后的笔记，不要任何额外说明。"""


def call_ollama(prompt, model=OLLAMA_MODEL):
    """Call ollama for note refinement."""
    try:
        result = subprocess.run(
            ["ollama", "run", model, prompt],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0:
            return result.stdout.strip()
        else:
            print(f"Ollama error: {result.stderr[:200]}")
            return None
    except FileNotFoundError:
        print("ollama not installed")
        return None
    except subprocess.TimeoutExpired:
        print("Ollama timeout")
        return None


def refine_with_llm(filepath, dry_run=False):
    """Refine a note using LLM assistance."""
    if not os.path.exists(filepath):
        return None

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    # Skip very small files
    if len(content) < 50:
        return None

    # Skip files that would overflow context
    if len(content) > 8000:
        print(f"  SKIP (too large): {os.path.basename(filepath)}")
        return None

    prompt = PROMPT_TEMPLATE.format(content=content)
    refined = call_ollama(prompt)

    if refined and refined != content:
        if dry_run:
            print(f"  Would refine: {os.path.basename(filepath)}")
        else:
            # Verify it starts with frontmatter or heading
            if refined.startswith("---") or refined.startswith("#"):
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(refined)
                return filepath
            else:
                print(f"  LLM output invalid, skipping")

    return None


def main():
    vault_path = sys.argv[1] if len(sys.argv) > 1 else "/mnt/e/wsl-data/obsidian-vault/hermes-kb"
    dry_run = "--dry-run" in sys.argv

    if not os.path.exists(vault_path):
        print(f"Vault not found: {vault_path}")
        return

    # Test ollama connection
    print(f"Testing ollama ({OLLAMA_MODEL})...")
    test = call_ollama("Say 'ready'")
    if not test:
        print("Ollama not available. Exit.")
        return
    print(f"Ollama ready: {test[:50]}")

    # Find notes
    md_files = []
    for root, _, files in os.walk(vault_path):
        for f in files:
            if f.endswith(".md"):
                md_files.append(os.path.join(root, f))

    print(f"Found {len(md_files)} notes")

    refined = []
    for i, fp in enumerate(md_files, 1):
        if i % 10 == 0:
            print(f"  Progress: {i}/{len(md_files)}")
        result = refine_with_llm(fp, dry_run)
        if result:
            refined.append(result)

    print(f"\n{'='*50}")
    print(f"LLM Refinement Summary")
    print(f"{'='*50}")
    print(f"Total:    {len(md_files)}")
    print(f"Refined:  {len(refined)}")

    for r in refined[:10]:
        print(f"  -> {os.path.basename(r)}")


if __name__ == "__main__":
    main()
