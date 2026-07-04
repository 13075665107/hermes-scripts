#!/usr/bin/env python3
"""Advanced YAML validation with schema checking (cerberus if available)."""

import os
import sys
import yaml
import json


try:
    from cerberus import Validator
    HAS_CERBERUS = True
except ImportError:
    HAS_CERBERUS = False


DEFAULT_SCHEMA = {
    "version": {"type": "string", "required": False},
    "name": {"type": "string", "required": False},
    "paths": {
        "type": "dict",
        "required": False,
        "schema": {
            "vault": {"type": "string", "required": False},
            "work_dir": {"type": "string", "required": False},
            "data_dir": {"type": "string", "required": False},
        }
    },
    "data_sources": {
        "type": "list",
        "required": False,
        "schema": {"type": "string"}
    },
    "trading": {
        "type": "dict",
        "required": False,
        "schema": {
            "max_position": {"type": "number", "required": False},
            "max_loss": {"type": "number", "required": False},
        }
    }
}


def validate_yaml_file(filepath, schema=None):
    """Validate a YAML file with optional schema."""
    if not os.path.exists(filepath):
        return {"status": "error", "message": f"File not found: {filepath}"}

    result = {
        "file": filepath,
        "exists": True,
        "size": os.path.getsize(filepath),
        "yaml_valid": False,
        "schema_valid": None,
        "top_keys": [],
        "errors": []
    }

    # Parse YAML
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        if not content.strip():
            result["errors"].append("Empty file")
            return result

        data = yaml.safe_load(content)
        result["yaml_valid"] = True

        if isinstance(data, dict):
            result["top_keys"] = list(data.keys())[:20]

        # Schema validation
        if HAS_CERBERUS and schema and isinstance(data, dict):
            v = Validator(schema, allow_unknown=True)
            if v.validate(data):
                result["schema_valid"] = True
            else:
                result["schema_valid"] = False
                result["errors"].extend(
                    [f"{k}: {v}" for k, v in v.errors.items()]
                )
        elif schema and not isinstance(data, dict):
            result["errors"].append("Schema validation requires dict root")

    except yaml.YAMLError as e:
        result["errors"].append(f"YAML parse error: {e}")
    except Exception as e:
        result["errors"].append(f"Error: {e}")

    return result


def validate_json_file(filepath):
    """Validate a JSON file."""
    if not os.path.exists(filepath):
        return {"status": "error", "message": f"File not found: {filepath}"}

    result = {"file": filepath, "exists": True, "json_valid": False}

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        result["json_valid"] = True
        result["type"] = type(data).__name__
        if isinstance(data, list):
            result["length"] = len(data)
    except json.JSONDecodeError as e:
        result["error"] = str(e)
    except Exception as e:
        result["error"] = str(e)

    return result


def main():
    if len(sys.argv) < 2:
        print("Usage: python validate_yaml2.py <file> [--schema <schema_file>]")
        sys.exit(1)

    filepath = sys.argv[1]

    # Determine file type
    ext = os.path.splitext(filepath)[1].lower()

    if ext in (".yaml", ".yml"):
        schema = DEFAULT_SCHEMA
        if "--schema" in sys.argv:
            idx = sys.argv.index("--schema")
            schema_file = sys.argv[idx + 1]
            if os.path.exists(schema_file):
                with open(schema_file) as f:
                    schema = yaml.safe_load(f)

        result = validate_yaml_file(filepath, schema)
        print(json.dumps(result, indent=2, ensure_ascii=False))

        if HAS_CERBERUS:
            print(f"\nCerberus schema validation: available")
        else:
            print(f"\nCerberus not installed (pip install cerberus for schema validation)")

    elif ext == ".json":
        result = validate_json_file(filepath)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    else:
        print(f"Unsupported file type: {ext}")
        print("Supported: .yaml, .yml, .json")


if __name__ == "__main__":
    main()
