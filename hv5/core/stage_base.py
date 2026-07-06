#!/usr/bin/env python3
"""
H-v5 Engine — Stage基类 v2.0

每个Stage是Pipeline中的一个独立执行单元。
v2.0 改进:
  - dataclass + ABC 联合使用（兼容.pyc的field()调用）
  - 新增 process() 方法（合并 gather_data + execute）
  - 向后兼容旧API（gather_data / execute 仍然可用）
  - 依赖声明从 Schema 自动获取
  - RetryPolicy 实际落地
  - Schema校验移到基类
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List


@dataclass
class RetryPolicy:
    """重试策略"""
    max_retries: int = 2
    retry_delay_seconds: float = 1.0
    backoff_multiplier: float = 2.0


@dataclass
class StageResult:
    """Stage执行结果 v2.0"""
    stage_name: str
    success: bool = False
    data: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    retry_count: int = 0
    recovered: bool = False
    duration_sec: float = 0.0
    validator_passed: bool = False

    @property
    def failed(self) -> bool:
        return not self.success


@dataclass
class BaseStage(ABC):
    """
    Stage基类 v2.0 — 所有业务Stage的父类。

    dataclass + ABC 联合使用，兼容.pyc文件中的 field() 调用。

    新API：覆盖 process() 即可
    旧API兼容：gather_data() + execute() 仍然工作

    生命周期:
      pre_validate → process → validate_output → commit
    """

    name: str = ''
    artifact_key: str = ''

    # v2.0: 依赖声明 — 会被 pipeline_schema.STAGE_SCHEMAS 覆盖
    dependencies: List[str] = field(default_factory=list)
    optional_dependencies: List[str] = field(default_factory=list)

    # 重试策略
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)

    def __post_init__(self):
        """dataclass的后初始化钩子 — 替代 __init__"""
        if not self.name:
            import re
            raw = self.__class__.__name__.replace('Stage', '')
            # CamelCase → snake_case: e.g. ToolCheck → tool_check
            self.name = re.sub(r'(?<!^)(?=[A-Z])', '_', raw).lower()
        if not self.artifact_key:
            self.artifact_key = self.name

        # 从STAGE_SCHEMAS获取依赖声明
        schema = self._get_schema()
        if schema:
            self.dependencies = schema.dependencies
            self.optional_dependencies = schema.optional_dependencies

    # ══════════════════════════════════════════════════
    # 新API（v2.0）
    # ══════════════════════════════════════════════════

    def process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行Stage逻辑 — 新API，合并 gather_data + execute。

        默认行为：调用旧API的 gather_data() 和 execute()
        子类可以直接覆盖此方法简化逻辑。
        """
        gathered = self.gather_data(context)
        ctx_with_gathered = dict(context)
        ctx_with_gathered['_gathered'] = gathered
        return self.execute(ctx_with_gathered)

    # ══════════════════════════════════════════════════
    # 旧API（向后兼容）
    # ══════════════════════════════════════════════════

    def gather_data(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """前置数据采集。旧API，默认空实现。"""
        return {}

    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """执行分析逻辑。旧API，默认空实现。"""
        return {}

    # ══════════════════════════════════════════════════
    # 生命周期方法
    # ══════════════════════════════════════════════════

    def pre_validate(self, context: Dict[str, Any]) -> 'ValidatorResult':
        """
        前置条件检查。

        默认：检查依赖Stage的数据是否就绪。
        子类可覆盖增加自定义检查。
        """
        from .pipeline_schema import ValidatorResult
        result = ValidatorResult(passed=True, stage_name=self.name)

        for dep in self.dependencies:
            if dep not in context:
                result.add_error(
                    f'缺少依赖Stage数据: {dep}',
                    recoverable=False,
                )

        return result

    def validate_output(self, output: Dict[str, Any]) -> 'ValidatorResult':
        """
        输出校验（v2.0 替换 validate()）。

        默认：根据Schema检查字段完整性。
        子类可覆盖增加自定义校验。
        """
        from .pipeline_schema import validate_json_structure
        schema = self._get_schema_config()
        if schema:
            return validate_json_structure(output, schema, self.name)
        from .pipeline_schema import ValidatorResult
        return ValidatorResult(passed=True, stage_name=self.name)

    def recover(
        self,
        error_result: StageResult,
        context: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        自动恢复。

        默认：依赖 RecoveryEngine 匹配策略。
        子类可覆盖实现自定义恢复逻辑。

        Returns:
            恢复后的数据，None表示不可修复
        """
        from .recovery import RecoveryEngine
        engine = RecoveryEngine()
        recovery_result = engine.recover(
            self.name, error_result.errors, context
        )
        if recovery_result:
            return recovery_result.data
        return None

    def commit(
        self,
        data: Dict[str, Any],
        store: Any,
    ) -> bool:
        """
        写入正式结果到Artifact Store。
        子类可覆盖自定义落盘逻辑。

        Args:
            data: Stage输出数据
            store: ArtifactStore实例

        Returns:
            是否成功
        """
        if not self.artifact_key:
            return False
        return store.write(self.artifact_key, data)

    # ══════════════════════════════════════════════════
    # 工具方法
    # ══════════════════════════════════════════════════

    def _get_schema(self) -> Optional[Any]:
        """获取本Stage的Schema"""
        from .pipeline_schema import STAGE_SCHEMAS
        return STAGE_SCHEMAS.get(self.artifact_key)

    def _get_schema_config(self) -> Dict[str, Any]:
        """获取Schema配置dict（兼容旧API）"""
        schema = self._get_schema()
        if schema:
            return {
                'required_fields': schema.required_fields,
                'critical_fields': schema.critical_fields,
                'optional_fields': schema.optional_fields,
                'description': schema.description,
                'gate_rule': schema.gate_rule,
            }
        return {}

    def _kwargs(self):
        """防止实例化时报错 —— 子类可用 kwargs={} 接收额外参数"""
        pass

    @staticmethod
    def estimate_tokens(data: Any) -> int:
        """估算JSON数据占用的token数"""
        import json
        try:
            text = json.dumps(data, ensure_ascii=False)
            return max(1, len(text) // 2)
        except (TypeError, ValueError):
            return 1
