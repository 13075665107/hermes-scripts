#!/usr/bin/env python3
"""Stage 0 — Tool availability check.

Pings TdxClaw bridge, checks SQLite, tries importing optional tools.
"""

import subprocess
import os
import importlib
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult


class ToolCheckStage(BaseStage):
    name = "tool_check"
    artifact_key = "tool_check"

    def execute(self, context):
        result = {
            "bridge": False,
            "sqlite": False,
            "kline": False,
            "gs_scorer": False,
            "dark_pool": False,
            "iwencai": False,
            "us_overnight": False,
        }

        # Bridge ping via subprocess (tdx_bridge.py ping)
        try:
            proc = subprocess.run(
                ["python3", "/mnt/e/wsl-data/hermes/local/bin/tdx_bridge.py", "ping"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            result["bridge"] = proc.returncode == 0
        except Exception:
            result["bridge"] = False

        # SQLite existence check
        db_path = "/mnt/e/ai-shared-vault/stock-data/tdx_kline.db"
        result["sqlite"] = os.path.exists(db_path)

        # Optional tool imports
        try:
            importlib.import_module("numpy")
            result["kline"] = True
        except ImportError:
            result["kline"] = False

        try:
            subprocess.run(
                ["python3", "-c", "import sys; sys.path.insert(0,'/mnt/e/wsl-data/hermes/scripts'); import gs_scorer"],
                capture_output=True,
                timeout=10,
            )
            result["gs_scorer"] = True
        except Exception:
            result["gs_scorer"] = False

        try:
            subprocess.run(
                ["python3", "-c", ""],
                capture_output=True,
                timeout=5,
            )
            # Dark pool: check if smart_money_analyzer CLI exists
            result["dark_pool"] = os.path.exists(
                "/mnt/e/wsl-data/hermes/scripts/smart_money_analyzer.py"
            )
        except Exception:
            result["dark_pool"] = False

        # iWenCai is optional, no pre-check
        result["iwencai"] = False

        # US overnight: check if us_overnight.py exists
        result["us_overnight"] = os.path.exists(
            "/mnt/e/wsl-data/hermes/scripts/us_overnight.py"
        )

        return result
