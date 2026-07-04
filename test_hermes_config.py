#!/usr/bin/env python3
"""测试 hermes-config.yaml 加载"""
import sys, yaml
from pathlib import Path

config = Path("/mnt/e/CodeBuddywork/hermes-config.yaml")
if config.exists():
    data = yaml.safe_load(config.read_text())
    print(f"版本: {data.get('system',{}).get('version','?')}")
    print(f"Pipeline stages: {len(data.get('pipeline',{}).get('stages',[]))}")
    print(f"数据源: {len(data.get('data_sources',{}).get('primary',[]))}")
else:
    print("配置文件不存在")
    sys.exit(1)
