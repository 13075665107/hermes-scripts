#!/usr/bin/env python3
"""YAML校验V2 — 高级schema检查"""
import sys, yaml
from pathlib import Path

SCHEMA = {"system": ["name", "version"], "paths": [], "data_sources": ["primary", "secondary"], "pipeline": ["entry", "stages"], "bridge": ["tdx_claw"], "reports": ["template_version"]}

def validate(filepath):
    data = yaml.safe_load(Path(filepath).read_text())
    errors = []
    for section, required_keys in SCHEMA.items():
        if section not in data: errors.append(f"缺失section: {section}")
        else:
            for k in required_keys:
                if k not in data[section]: errors.append(f"缺失: {section}.{k}")
    return errors

if __name__ == '__main__':
    errors = validate("/mnt/e/CodeBuddywork/hermes-config.yaml")
    if errors:
        for e in errors: print(f"  FAIL: {e}")
    else:
        print("  OK: 配置校验通过")
