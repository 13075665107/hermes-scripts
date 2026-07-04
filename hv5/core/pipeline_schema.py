#!/usr/bin/env python3
"""Pipeline 数据结构定义"""
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class ValidatorResult:
    passed: bool
    stage_name: str = ""
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def add_error(self, msg, recoverable=False):
        self.errors.append(msg)
        if not recoverable:
            self.passed = False

    def add_warning(self, msg):
        self.warnings.append(msg)
