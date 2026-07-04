#!/usr/bin/env python3
"""Pipeline控制器 — 编排15个Stage的执行流程"""
import time
from datetime import datetime
from pathlib import Path
from core.artifact_store import ArtifactStore
from core.execution_ledger import ExecutionLedger


class PipelineAborted(Exception):
    pass


class PipelineResult:
    def __init__(self):
        self.success = False
        self.errors = []
        self.completed_stages = []
        self.failed_stages = []
        self.total_duration = 0


class PipelineController:
    """编排所有Stage执行"""

    def __init__(self, stages, artifacts_dir, data_dir):
        self.stages = stages
        self.store = ArtifactStore(artifacts_dir)
        self.ledger = ExecutionLedger(data_dir)
        self.context = {}

    def run(self, start_stage=None):
        result = PipelineResult()
        started_at = datetime.now()
        print(f"\n{'=' * 60}")
        print(f"  H-v5 Engine — 选股执行引擎 v5.0")
        print(f"  流程由程序控制，不受AI干预")
        print(f"{'=' * 60}\n")

        # 加载已有成果
        existing = self.store.list_artifacts()
        if existing:
            print(f"  📦 加载已有成果: {', '.join(existing.keys())}")

        skip_until = start_stage is not None
        context = {}

        for i, stage in enumerate(self.stages):
            stage_num = i + 1
            print(f"\n{'=' * 50}")
            print(f"  ▶ [{stage_num}/{len(self.stages)}] Stage: {stage.name}")
            print(f"{'=' * 50}")

            # 是否跳过
            if skip_until and stage.name != start_stage:
                if self.store.exists(stage.artifact_key):
                    print(f"  📦 加载已有成果: {stage.name}")
                    context[stage.artifact_key] = self.store.load(stage.artifact_key)
                    continue
            elif skip_until and stage.name == start_stage:
                skip_until = False

            # 已有成果则跳过
            if not skip_until and self.store.exists(stage.artifact_key):
                print(f"  📦 加载已有成果: {stage.name}")
                cached = self.store.load(stage.artifact_key)
                if cached:
                    context[stage.artifact_key] = cached
                    continue

            try:
                t0 = time.time()
                print(f"  → execute() ...")

                # 校验
                if not stage.pre_validate(context):
                    raise PipelineAborted(f"{stage.name}: 前置校验失败")

                # 执行
                output = stage.execute(context)

                # 保存
                self.store.save(stage.artifact_key, output)
                context[stage.artifact_key] = output

                elapsed = time.time() - t0
                result.completed_stages.append(stage.name)
                print(f"  ✅ [{stage_num}/{len(self.stages)}] {stage.name} 完成")

            except PipelineAborted as e:
                print(f"  ⛔ [{stage_num}/{len(self.stages)}] {stage.name} 终止: {e}")
                result.errors.append(str(e))
                result.failed_stages.append(stage.name)
                break
            except Exception as e:
                print(f"  ❌ [{stage_num}/{len(self.stages)}] {stage.name} 失败: {e}")
                result.errors.append(f"{stage.name}: {e}")
                result.failed_stages.append(stage.name)

                # 尝试恢复
                recovered = stage.recover(context)
                if recovered:
                    self.store.save(stage.artifact_key, recovered)
                    context[stage.artifact_key] = recovered

        result.total_duration = (datetime.now() - started_at).total_seconds()
        result.success = len(result.failed_stages) == 0

        print(f"\n{'=' * 60}")
        print(f"  执行摘要:")
        print(f"  已完成: {len(result.completed_stages)} stages")
        print(f"  失败: {len(result.failed_stages)} stages")
        print(f"  重试: 0 stages")
        print(f"  总耗时: {result.total_duration:.2f}s")
        print(f"{'=' * 60}\n")

        if result.success:
            print("✅ Pipeline 执行完成。\n")

        return result
