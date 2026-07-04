#!/usr/bin/env python3
"""校��� YAML 配置文件格式和完整性"""
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[error] 需要 pyyaml: pip install pyyaml")
    sys.exit(1)

REQUIRED_SECTIONS = ["system", "paths", "data_sources", "pipeline", "bridge", "reports", "scripts"]
VALIDATE_FILES = ["hermes-config.yaml"]

def validate_yaml(filepath):
    """校验 YAML 文件"""
    errors = []
    
    if not filepath.exists():
        return [f"文件不存在: {filepath}"]
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        return [f"YAML 格式错误: {e}"]
    
    if not data:
        return [f"文件为空"]
    
    # 关键路径检查
    paths = data.get("paths", {})
    for key, val in paths.items():
        p = Path(val)
        if not p.exists():
            errors.append(f"路径不存在: paths.{key} = {val}")
    
    # Pipeline stages 完备性
    pipeline = data.get("pipeline", {})
    stages = pipeline.get("stages", [])
    if len(stages) < 10:
        errors.append(f"Pipeline stages 不足: {len(stages)} < 10")
    
    return errors

def main():
    base = Path("/mnt/e/CodeBuddywork")
    all_ok = True
    
    for fname in VALIDATE_FILES:
        fpath = base / fname
        print(f"校验: {fname}")
        errors = validate_yaml(fpath)
        if errors:
            all_ok = False
            for e in errors:
                print(f"  ❌ {e}")
        else:
            print(f"  ✅ 通过")
    
    sys.exit(0 if all_ok else 1)

if __name__ == '__main__':
    main()
