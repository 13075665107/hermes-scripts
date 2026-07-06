#!/usr/bin/env python3
"""
H-v5 Engine — 流程控制器 (Pipeline Controller) v2.0

DAG编排器：
  按顺序执行Stage → 检查依赖 → Gate门禁 → 记账 → 重试 → 决定是否继续。

v2.0 改进:
  - 异常处理死区修复（不再有 sys.exit() 后的死代码）
  - 明确的退出码: 0=成功 1=Gate阻断 2=部分完成 3=系统错误
  - DAG依赖检查: 执行前验证所有依赖已就绪
  - RetryPolicy落地: 失败后自动重试
  - Gate规则优化: 错误信息更清晰
"""

import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import time

from .stage_base import BaseStage, StageResult, RetryPolicy
from .pipeline_schema import (
    ValidatorResult, GATE_RULES, STAGE_SCHEMAS,
    validate_data_freshness,
)
from .artifact_store import ArtifactStore
from .execution_ledger import ExecutionLedger
from .recovery import RecoveryEngine
from .config import CFG


class PipelineAborted(Exception):
    """Pipeline终止异常 — Gate阻断时抛出"""
    def __init__(self, message: str = '', exit_code: int = 1):
        super().__init__(message)
        self.exit_code = exit_code


class PipelineSystemError(Exception):
    """Pipeline系统错误 — 异常/文件未找到等"""
    pass


class PipelineController:
    """
    H-v5 Engine 核心控制器 v2.0

    职责：
      - 编排Stage执行顺序
      - 检查Stage依赖
      - 执行生命周期（pre_validate → process → validate_output → commit）
      - Gate门禁判断
      - 自动重试和恢复
      - 状态持久化
      - 账本记录
    """

    def __init__(self, work_dir: str):
        self.work_dir = Path(work_dir)
        self.dag: List[Tuple[str, BaseStage]] = []  # (key, stage)
        self.context: Dict[str, dict] = {}
        self.state: dict = {}
        self.current_stage: Optional[str] = None

        # 核心组件
        self.artifact_store = ArtifactStore(
            str(self.work_dir / 'artifacts')
        )
        self.ledger = ExecutionLedger(
            str(self.work_dir / 'data')
        )
        self.recovery_engine = RecoveryEngine()

        # 执行统计
        self.stage_results: Dict[str, StageResult] = {}

    def register_stage(self, stage: BaseStage):
        """注册一个Stage到DAG"""
        self.dag.append((stage.artifact_key, stage))

    # ══════════════════════════════════════════════════
    # 主入口
    # ══════════════════════════════════════════════════

    def run(self, start_stage: Optional[str] = None) -> StageResult:
        """
        主入口：按DAG顺序执行所有Stage。

        Args:
            start_stage: 断点恢复时的起始Stage名

        Returns:
            StageResult (pipeline级)

        Raises:
            PipelineAborted: Gate阻断（带退出码）
            PipelineSystemError: 系统级错误
        """
        self.ledger.pipeline_started_at = datetime.now().isoformat()
        self._print_banner()
        self._load_state()
        self._preload_artifacts()

        skip_mode = start_stage is not None
        final_result = StageResult('pipeline', success=True)

        total = len(self.dag)

        try:
            for idx, (stage_key, stage) in enumerate(self.dag):
                self.current_stage = stage_key

                # ── 断点恢复：跳到指定Stage ──
                if skip_mode:
                    if stage_key != start_stage:
                        print(
                            f'  ⏭ [{idx + 1}/{total}] {stage_key} '
                            f'— 跳过（断点从 {start_stage} 开始）'
                        )
                        self.ledger.record_skip(
                            stage_key, f'断点恢复跳过'
                        )
                        continue
                    skip_mode = False

                # ── 已有成果：跳过 ──
                if self.artifact_store.exists(stage_key):
                    data = self.artifact_store.read(stage_key)
                    if data:
                        self.context[stage_key] = data
                        print(
                            f'  ✅ [{idx + 1}/{total}] {stage_key} '
                            f'— 已有成果，跳过'
                        )
                        self.ledger.record_skip(
                            stage_key, '已有成果'
                        )
                        continue

                print(f'\n{"=" * 50}')
                print(
                    f'  ▶ [{idx + 1}/{total}] Stage: {stage_key}'
                )
                print(f'{"=" * 50}')

                # ── 执行Stage ──
                result = self._execute_stage(stage, stage_key, idx)

                # ── 处理结果 ──
                if not result.success:
                    # Gate阻断会 raise PipelineAborted
                    self._handle_stage_failure(result, stage, idx)
                    # _handle_stage_failure可能continue
                    final_result = result
                else:
                    self._save_state()
                    self.context[stage_key] = result.data

                self.stage_results[stage_key] = result

        except PipelineAborted as e:
            # Gate阻断 — 正常终止，带退出码
            print(
                f'\n⛔ Pipeline Gate阻断: {e}'
            )
            final_result.success = False
            final_result.errors.append(str(e))
            self._print_summary()
            self.ledger.save()
            raise

        except PipelineSystemError as e:
            # 系统错误 — 异常终止
            print(
                f'\n💥 Pipeline系统错误: {e}'
            )
            final_result.success = False
            final_result.errors.append(str(e))
            self._print_summary()
            self.ledger.save()
            raise

        except Exception as e:
            # 未预期异常
            import traceback
            print(
                f'\n💥 未处理异常: {type(e).__name__}: {e}'
            )
            traceback.print_exc()
            final_result.success = False
            final_result.errors.append(
                f'{type(e).__name__}: {e}'
            )
            self._print_summary()
            self.ledger.save()
            raise PipelineSystemError(str(e)) from e

        # ── 正常完成 ──
        final_result.success = True
        self._print_summary()
        self.ledger.save()
        print('\n✅ Pipeline 执行完成。')
        return final_result

    # ══════════════════════════════════════════════════
    # Stage 执行
    # ══════════════════════════════════════════════════

    def _execute_stage(
        self,
        stage: BaseStage,
        stage_key: str,
        idx: int,
    ) -> StageResult:
        """
        执行单个Stage的完整生命周期。

        流程：
          1. pre_validate → 检查依赖
          2. process → 执行逻辑
          3. validate_output → 校验结果
          4. commit → 写入成果
          5. 失败 → recover → 重试

        Returns:
            StageResult
        """
        result = StageResult(stage_key)
        input_data = dict(self.context)

        self.ledger.record_start(stage_key, input_data)

        # ── Step 1: 前置检查 ──
        vr = stage.pre_validate(self.context)
        if not vr.passed:
            return self._handle_pre_validation_failure(
                result, stage, vr
            )

        # ── Step 2: 执行（带重试） ──
        retry_count = 0
        max_retries = stage.retry_policy.max_retries
        last_error = ''

        while retry_count <= max_retries:
            try:
                t0 = time.time()
                output = stage.process(self.context)
                duration = time.time() - t0
                result.duration_sec = round(duration, 2)
                result.data = output
                break
            except Exception as e:
                retry_count += 1
                last_error = f'{type(e).__name__}: {e}'
                result.errors.append(last_error)
                print(
                    f'  ⚠️ [{stage_key}] 执行异常 #{retry_count}: {e}'
                )

                if retry_count <= max_retries:
                    delay = (
                        stage.retry_policy.retry_delay_seconds
                        * (stage.retry_policy.backoff_multiplier ** (retry_count - 1))
                    )
                    print(f'  ⏳ 等待 {delay:.1f}s 后重试...')
                    time.sleep(delay)
                else:
                    print(f'  ❌ [{stage_key}] 超过最大重试次数 {max_retries}')
                    break

        if last_error:
            result.success = False
            result.retry_count = retry_count
            self.ledger.record_end(
                stage_key, False,
                errors=result.errors,
                retry_count=retry_count,
            )
            return result

        # ── Step 3: 输出校验 ──
        vr = stage.validate_output(output)
        result.validator_passed = vr.passed

        # ⚠️ v2.0 BUGFIX: StageResult.success 默认False，通过后必须设为True
        if vr.passed:
            result.success = True

        if not vr.passed:
            result.errors = vr.errors
            result.warnings = vr.warnings

            # 尝试恢复
            if vr.recoverable and retry_count <= max_retries:
                print(
                    f'  🔧 [{stage_key}] 校验失败，尝试自动恢复...'
                )
                recovered_data = stage.recover(result, self.context)
                if recovered_data is not None:
                    result.data = recovered_data
                    result.recovered = True
                    result.retry_count += 1
                    print(f'  ✅ 恢复成功')
                    vr = stage.validate_output(recovered_data)
                    result.validator_passed = vr.passed

            if not result.validator_passed:
                result.success = False

        # ── Step 4: 写入成果 ──
        if result.success or result.validator_passed:
            stage.commit(result.data, self.artifact_store)

        # ── 记录账本 ──
        self.ledger.record_end(
            stage_key,
            result.success,
            output_data=output if result.success else None,
            errors=result.errors if not result.success else None,
            warnings=result.warnings,
            retry_count=retry_count,
            recovered=result.recovered,
        )

        return result

    def _handle_pre_validation_failure(
        self,
        result: StageResult,
        stage: BaseStage,
        vr: ValidatorResult,
    ) -> StageResult:
        """前置检查失败处理"""
        result.success = False
        result.errors = vr.errors

        self.ledger.record_end(
            result.stage_name,
            False,
            errors=vr.errors,
        )

        gate = GATE_RULES.get(stage.artifact_key, {})
        on_failure = gate.get('on_failure', 'terminate')
        msg_template = gate.get(
            'message_template',
            f'Stage {result.stage_name} 前置检查失败',
        )

        msg = msg_template.format(
            failed_tools=', '.join(vr.errors),
            cnt=str(len(vr.errors)),
        )

        print(
            f'\n{"!" * 50}\n'
            f'  GATE: {result.stage_name}\n'
            f'  {msg}\n'
            f'{"!" * 50}'
        )
        raise PipelineAborted(msg, exit_code=1)

    def _handle_stage_failure(
        self,
        result: StageResult,
        stage: BaseStage,
        idx: int,
    ):
        """
        处理Stage失败：检查Gate规则 → 决定是否终止Pipeline。

        Gate行为:
          - 'terminate' → 终止Pipeline
          - 'terminate_with_message' → 终止并打印自定义消息
          - 'continue' → 记录警告并继续
        """
        gate = GATE_RULES.get(stage.artifact_key, {})
        on_failure = gate.get('on_failure', 'terminate')

        if on_failure == 'continue':
            msg_template = gate.get(
                'message_template',
                'Gate放行（继续）',
            )
            msg = msg_template.format(
                failed_tools=', '.join(result.errors),
                cnt=str(len(result.errors)),
            )
            print(f'  ⚠️ {stage.artifact_key} 门禁放行: {msg}')
            return

        if on_failure == 'terminate_with_message':
            msg = gate.get(
                'l1_s_message',
                f'Gate阻断: {result.stage_name}',
            )
        else:
            msg_template = gate.get(
                'message_template',
                f'Stage {result.stage_name} 失败',
            )
            msg = msg_template.format(
                failed_tools=', '.join(result.errors),
                cnt=str(len(result.errors)),
            )

        print(
            f'\n{"!" * 50}\n'
            f'  GATE BLOCKED: {result.stage_name}\n'
            f'  {msg}\n'
            f'{"!" * 50}'
        )
        raise PipelineAborted(msg, exit_code=1)

    # ══════════════════════════════════════════════════
    # 状态管理
    # ══════════════════════════════════════════════════

    def _load_state(self):
        """从状态文件恢复上下文"""
        state_path = self.work_dir / 'data' / 'pipeline_state.json'
        if state_path.exists():
            try:
                self.state = json.loads(
                    state_path.read_text(encoding='utf-8')
                )
                self.context = self.state.get('context', {})
            except json.JSONDecodeError:
                self.state = {}

    def _preload_artifacts(self):
        """从artifact_store加载所有已有成果到context（断点恢复关键）"""
        artifacts = self.artifact_store.list_artifacts()
        for stage_key in artifacts:
            if stage_key in self.context:
                continue
            data = self.artifact_store.read(stage_key)
            if not data:
                continue
            self.context[stage_key] = data
            print(f'  📦 加载已有成果: {stage_key}')

    def _save_state(self):
        """保存当前Pipeline状态（每个Stage成功后调用）"""
        state_path = self.work_dir / 'data' / 'pipeline_state.json'
        self.state = {
            'current_stage': self.current_stage,
            'completed_stages':
                self.artifact_store.get_completed_stages(),
            'started_at': self.ledger.pipeline_started_at,
            'updated_at': datetime.now().isoformat(),
        }
        state_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            state_path.write_text(
                json.dumps(self.state, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
        except OSError:
            pass

    # ══════════════════════════════════════════════════
    # 查询API
    # ══════════════════════════════════════════════════

    def get_state(self) -> dict:
        """获取当前Pipeline状态"""
        completed = self.artifact_store.get_completed_stages()
        next_stage = self.artifact_store.get_next_stage(self.dag)
        return {
            'completed': completed,
            'next_stage': next_stage,
            'artifacts':
                self.artifact_store.list_artifacts(),
            'ledger_summary':
                self.ledger.get_summary(),
        }

    # ══════════════════════════════════════════════════
    # 输出
    # ══════════════════════════════════════════════════

    def _print_banner(self):
        print(
            '\n' + '=' * 60 + '\n'
            '  H-v5 Engine — 选股执行引擎 v2.0\n'
            '  流程由程序控制，不受AI干预\n'
            '  DAG依赖检查 | 自动重试 | Gate门禁\n'
            + '=' * 60
        )

    def _print_summary(self):
        summary = self.ledger.get_summary()
        print(
            f'\n{"=" * 60}\n'
            f'  执行摘要:\n'
            f'  已完成: {summary["stages_completed"]} stages\n'
            f'  失败: {summary["stages_failed"]} stages\n'
            f'  跳过: {summary["stages_skipped"]} stages\n'
            f'  重试: {summary["stages_retried"]} stages\n'
            f'  总耗时: {summary["total_duration_sec"]}s\n'
            + '=' * 60
        )

    # ── 工具方法 ──

    @staticmethod
    def _estimate_tokens(data: dict) -> int:
        """估算JSON数据占用的token数"""
        try:
            text = json.dumps(data, ensure_ascii=False)
            return max(1, len(text) // 2)
        except (TypeError, ValueError):
            return 1
