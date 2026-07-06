#!/usr/bin/env python3
"""
H-v5 Engine — 统一配置层 v2.0
集中管理所有路径、端口、超时，消除代码内硬编码。
支持环境变量覆盖（适用于容器/测试场景）。
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


def _env(key: str, default: str) -> str:
    """环境变量覆盖，方便测试/容器部署"""
    return os.environ.get(f'HV5_{key}', default)


@dataclass
class PipelineConfig:
    """Pipeline 全局配置"""

    # ── 引擎路径 ──
    engine_dir: str = field(default_factory=lambda: _env(
        'ENGINE_DIR', str(Path(__file__).parent.parent)
    ))

    # ── 数据存储 ──
    db_path: str = field(default_factory=lambda: _env(
        'DB_PATH', '/mnt/e/ai-shared-vault/stock-data/tdx_kline.db'
    ))
    data_dir: str = field(default_factory=lambda: _env(
        'DATA_DIR', '/mnt/e/CodeBuddywork/data'
    ))
    report_dir: str = field(default_factory=lambda: _env(
        'REPORT_DIR',
        '/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告'
    ))

    # ── 脚本路径 ──
    tdx_tools: str = field(default_factory=lambda: _env(
        'TDX_TOOLS', '/mnt/e/wsl-data/hermes/scripts/tdx_tools.py'
    ))
    tdx_bridge: str = field(default_factory=lambda: _env(
        'TDX_BRIDGE', '/mnt/e/wsl-data/hermes/local/bin/tdx_bridge.py'
    ))
    kline_pattern: str = field(default_factory=lambda: _env(
        'KLINE_PATTERN', '/mnt/e/wsl-data/hermes/local/bin/kline_pattern.py'
    ))
    gs_scorer: str = field(default_factory=lambda: _env(
        'GS_SCORER', '/mnt/e/wsl-data/hermes/scripts/gs_scorer.py'
    ))
    us_overnight: str = field(default_factory=lambda: _env(
        'US_OVERNIGHT', '/mnt/e/CodeBuddywork/scripts/us_overnight.py'
    ))
    iwencai_cli: str = field(default_factory=lambda: _env(
        'IWENCAI_CLI',
        '/mnt/e/ai-shared-vault/skills/hithink-astock-selector/scripts/cli.py'
    ))
    mx_finance: str = field(default_factory=lambda: _env(
        'MX_FINANCE',
        '/mnt/e/ai-shared-vault/skills/mx-skills/mx-finance-search/scripts/get_data.py'
    ))

    # ── 网络 ──
    bridge_url: str = field(default_factory=lambda: _env(
        'BRIDGE_URL', 'http://localhost:8643'
    ))
    bridge_timeout: int = field(default_factory=lambda: int(
        _env('BRIDGE_TIMEOUT', '10')
    ))

    # ── 性能 ──
    bridge_max_concurrent: int = field(default_factory=lambda: int(
        _env('BRIDGE_MAX_CONCURRENT', '2')
    ))
    kline_timeout: int = field(default_factory=lambda: int(
        _env('KLINE_TIMEOUT', '15')
    ))
    subprocess_timeout: int = field(default_factory=lambda: int(
        _env('SUBPROCESS_TIMEOUT', '30')
    ))
    iwencai_timeout: int = field(default_factory=lambda: int(
        _env('IWENCAI_TIMEOUT', '30')
    ))

    # ── 报告 ──
    holding_path: str = field(default_factory=lambda: _env(
        'HOLDING_PATH',
        '/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告'
        '/持仓信息/持仓记录.md'
    ))

    # ── Artifacts ──
    artifacts_dir: str = ''

    def __post_init__(self):
        if not self.artifacts_dir:
            self.artifacts_dir = str(Path(self.engine_dir) / 'artifacts')

    @property
    def engine_path(self) -> Path:
        return Path(self.engine_dir)

    @property
    def artifacts_path(self) -> Path:
        return Path(self.artifacts_dir)

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir)

    @property
    def report_path(self) -> Path:
        return Path(self.report_dir)

    # ── 退出码 ──
    EXIT_SUCCESS: int = 0
    EXIT_GATE_BLOCKED: int = 1
    EXIT_PARTIAL: int = 2
    EXIT_SYSTEM_ERROR: int = 3

    def as_dict(self) -> dict:
        return {
            k: str(v) if isinstance(v, Path) else v
            for k, v in self.__dict__.items()
            if not k.startswith('_') and k.isupper() is False
        }


# 全局单例
CFG = PipelineConfig()
