#!/usr/bin/env python3
"""Factor Lab Data Schemas"""
from dataclasses import dataclass
from typing import Optional
from datetime import datetime


@dataclass
class RecHistoryRow:
    code: str
    name: str = ""
    rec_date: str = ""
    gs_score: int = 0
    l2_grade: str = "S"
    l2_pass: int = 0
    factors: dict = None


@dataclass
class FactorStat:
    factor_name: str
    threshold: float
    horizon: str = "t3"
    total: int = 0
    wins: int = 0
    winrate: float = 0.0
    avg_return: float = 0.0
    effective: bool = False
