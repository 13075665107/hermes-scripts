#!/usr/bin/env python3
"""Test hermes-config.yaml loading."""

import os
import sys
import yaml

DEFAULT_CONFIG_PATHS = [
    "/mnt/e/wsl-data/hermes/hermes-config.yaml",
    "/mnt/e/wsl-data/hermes/config.yaml",
    os.path.expanduser("~/.hermes/config.yaml"),
    "hermes-config.yaml",
]


def load_hermes_config(config_path=None):
    """Load and validate hermes configuration."""
    # Find config file
    if config_path:
        paths = [config_path]
    else:
        paths = DEFAULT_CONFIG_PATHS

    config = None
    loaded_path = None

    for path in paths:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    config = yaml.safe_load(f)
                loaded_path = path
                break
            except yaml.YAMLError as e:
                print(f"YAML error in {path}: {e}")
            except Exception as e:
                print(f"Error reading {path}: {e}")

    if config is None:
        print("No config file found.")
        return None

    return {"path": loaded_path, "config": config}


def validate_config(config):
    """Basic validation of config structure."""
    issues = []
    warnings = []

    if not isinstance(config, dict):
        issues.append("Config root must be a dict")
        return issues, warnings

    # Check common sections
    for section in ["data_sources", "models", "paths", "trading"]:
        if section in config:
            print(f"  Section '{section}': OK")
        else:
            warnings.append(f"Missing section: {section}")

    return issues, warnings


def main():
    config_path = sys.argv[1] if len(sys.argv) > 1 else None

    print("=" * 50)
    print("HERMES CONFIG TEST")
    print("=" * 50)

    result = load_hermes_config(config_path)
    if result is None:
        print("FAIL: No config loaded")
        sys.exit(1)

    print(f"Loaded: {result['path']}")
    config = result["config"]

    if config:
        print(f"Top-level keys: {list(config.keys())}")
    else:
        print("Config is empty")

    issues, warnings = validate_config(config)

    if issues:
        print(f"\nISSUES ({len(issues)}):")
        for i in issues:
            print(f"  ERROR: {i}")

    if warnings:
        print(f"\nWARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  WARN: {w}")

    if not issues:
        print("\nConfig loaded successfully")
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
