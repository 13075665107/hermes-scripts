#!/usr/bin/env python3
"""Pipeline Stage 基类"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class BaseStage(ABC):
    """所有Stage的基类"""
    name: str = "base"
    artifact_key: str = "base"

    def pre_validate(self, context: Dict) -> bool:
        """前置校验，默认通过"""
        return True

    @abstractmethod
    def execute(self, context: Dict) -> Dict:
        """执行阶段逻辑，返回产出"""
        pass

    def validate(self, output: Dict) -> Any:
        """后置校验"""
        from core.pipeline_schema import ValidatorResult
        return ValidatorResult(passed=True, stage_name=self.name)

    def gather_data(self, context: Dict) -> Dict:
        """收集阶段所需数据"""
        return {}

    def recover(self, context: Dict) -> Optional[Dict]:
        """从错误中恢复"""
        return None

    def commit(self, context: Dict) -> None:
        """提交阶段产出"""
        pass
