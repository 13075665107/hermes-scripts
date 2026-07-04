#!/usr/bin/env python3
"""调试配置加载 — 打印所有解析出的配置项"""
import sys
import yaml
from pathlib import Path

CONFIG_FILE = Path("/mnt/e/CodeBuddywork/hermes-config.yaml")

def dump_config(data, prefix=""):
    """递归打印配置"""
    if isinstance(data, dict):
        for key, val in data.items():
            if isinstance(val, (dict, list)):
                print(f"{prefix}{key}:")
                dump_config(val, prefix + "  ")
            else:
                print(f"{prefix}{key}: {val}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                dump_config(item, prefix + "  - ")
            else:
                print(f"{prefix}  - {item}")

def main():
    if not CONFIG_FILE.exists():
        print(f"[error] 配置文件不存在: {CONFIG_FILE}")
        sys.exit(1)
    
    with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    print(f"=== Hermes 配置 ({CONFIG_FILE}) ===\n")
    dump_config(config)

if __name__ == '__main__':
    main()
