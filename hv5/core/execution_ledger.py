#!/usr/bin/env python3
"""
H-v5 Engine — 执行账本 (Execution Ledger) v2.0

记录每个Stage的执行信息：
  - 耗时、Token估计
  - 输入输出Hash
  - 验证结果、重试次数
  - 支持落盘和摘要
"""

import json
import hashlib
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional
from datetime import datetime


@dataclass
class StageRecord:
    """单个Stage的执行记录"""
    stage_name: str
    status: str = 'pending'  # pending | running | success | failed | skipped
    started_at: str = ''
    finished_at: str = ''
    duration_sec: float = 0.0
    input_hash: str = ''
    output_hash: str = ''
    validator_passed: bool = False
    retry_count: int = 0
    recovered: bool = False
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    token_estimate: int = 0


class ExecutionLedger:
    """
    执行账本。

    记录Pipeline中每个Stage的执行轨迹。
    支持：
      - 逐Stage记���
      - 落盘到 data/ledger_{date}.json
      - 摘要生成
    """

    def __init__(self, data_dir: str):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.pipeline_started_at: str = ''
        self.completed_stages: List[str] = []
        self.failed_stages: List[str] = []
        self.skipped_stages: List[str] = []
        self._records: Dict[str, StageRecord] = {}

    # ── 记录API ──

    def record_start(self, stage_name: str, input_data: Optional[dict] = None):
        """记录Stage开始"""
        record = StageRecord(
            stage_name=stage_name,
            status='running',
            started_at=datetime.now().isoformat(),
        )
        if input_data:
            record.input_hash = self._hash_data(input_data)
        self._records[stage_name] = record

    def record_end(
        self,
        stage_name: str,
        success: bool,
        output_data: Optional[dict] = None,
        errors: Optional[List[str]] = None,
        warnings: Optional[List[str]] = None,
        retry_count: int = 0,
        recovered: bool = False,
    ):
        """记录Stage结束"""
        record = self._records.get(stage_name)
        if not record:
            record = StageRecord(stage_name=stage_name)
            record.started_at = datetime.now().isoformat()

        record.finished_at = datetime.now().isoformat()
        if record.started_at:
            start = datetime.fromisoformat(record.started_at)
            end = datetime.fromisoformat(record.finished_at)
            record.duration_sec = (end - start).total_seconds()

        record.status = 'success' if success else 'failed'
        record.retry_count = retry_count
        record.recovered = recovered
        record.validator_passed = success

        if output_data:
            record.output_hash = self._hash_data(output_data)
            record.token_estimate = max(1, len(json.dumps(
                output_data, ensure_ascii=False
            )) // 2)

        if errors:
            record.errors = errors
        if warnings:
            record.warnings = warnings

        self._records[stage_name] = record

        if success:
            self.completed_stages.append(stage_name)
        else:
            self.failed_stages.append(stage_name)

    def record_skip(self, stage_name: str, reason: str = ''):
        """记录Stage被跳过"""
        record = StageRecord(
            stage_name=stage_name,
            status='skipped',
            errors=[reason] if reason else [],
        )
        self._records[stage_name] = record
        self.skipped_stages.append(stage_name)

    # ── 查询API ──

    def get_record(self, stage_name: str) -> Optional[StageRecord]:
        """获取单个Stage记录"""
        return self._records.get(stage_name)

    def get_summary(self) -> Dict[str, Any]:
        """生成执行摘要"""
        total = len(self._records)
        completed = len(self.completed_stages)
        failed = len(self.failed_stages)
        skipped = len(self.skipped_stages)
        total_duration = sum(
            r.duration_sec for r in self._records.values()
        )
        total_retries = sum(
            r.retry_count for r in self._records.values()
        )

        return {
            'stages_total': total,
            'stages_completed': completed,
            'stages_failed': failed,
            'stages_skipped': skipped,
            'stages_retried': total_retries,
            'total_duration_sec': round(total_duration, 1),
            'pipeline_started_at': self.pipeline_started_at,
        }

    def get_all_records(self) -> Dict[str, dict]:
        """获取所有记录"""
        return {
            name: asdict(record)
            for name, record in self._records.items()
        }

    # ── 持久化 ──

    def load(self, date_str: str) -> Optional[dict]:
        """加载指定日期的执行记录"""
        path = self.data_dir / f'ledger_{date_str}.json'
        if path.exists():
            try:
                return json.loads(path.read_text(encoding='utf-8'))
            except (json.JSONDecodeError, OSError):
                return None
        return None

    def save(self):
        """保存执行记录"""
        date_str = datetime.now().strftime('%Y%m%d')
        path = self.data_dir / f'ledger_{date_str}.json'

        data = {
            'pipeline_started_at': self.pipeline_started_at,
            'completed_stages': self.completed_stages,
            'failed_stages': self.failed_stages,
            'skipped_stages': self.skipped_stages,
            'records': self.get_all_records(),
            'summary': self.get_summary(),
            'saved_at': datetime.now().isoformat(),
        }

        try:
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
        except OSError as e:
            print(f'  ⚠️ Ledger保存失败: {e}')

    # ── 内部方法 ──

    @staticmethod
    def _hash_data(data: dict) -> str:
        """生成数据的SHA256哈希"""
        try:
            content = json.dumps(data, sort_keys=True, ensure_ascii=False)
            return hashlib.sha256(content.encode()).hexdigest()[:16]
        except (TypeError, ValueError):
            return ''
