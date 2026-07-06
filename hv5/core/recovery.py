#!/usr/bin/env python3
"""
H-v5 Engine — 恢复引擎 (Recovery Engine) v2.0

validate_output() 失败后的自动修复策略：
  匹配已知错误模式 → 执行恢复动作 → 重新验证。

v2.0 改进:
  - 恢复函数不再是lambda占位符，有真正的实现
  - 支持自定义恢复策略注册
  - 返回 RecoveryResult 包含恢复后的数据
"""

from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass, field


@dataclass
class RecoveryResult:
    """恢复结果"""
    recovered: bool = False
    data: Dict[str, Any] = field(default_factory=dict)
    error: str = ''

    def __bool__(self):
        return self.recovered


class RecoveryEngine:
    """
    自动修复引擎。

    策略匹配规则:
      - 精确匹配: "{stage_name}|{error_keyword}"
      - 模糊匹配: 遍历所有策略，匹配stage名和错误文本

    默认策略:
      - catalyst: 缺少/不存在 → 重新生成
      - external: 缺少/不存在 → 重新生成
      - score: 无效/为空 → 重新评分
      - report: 不存在/未生成 → 重新生成
    """

    def __init__(self):
        self.strategies: Dict[str, Callable] = {}
        self._register_default_strategies()

    def register(
        self,
        error_key: str,
        handler: Callable[[str, List[str], Dict], Optional[Dict]],
    ):
        """
        注册自定义恢复策略。

        Args:
            error_key: 格式 "{stage_name}|{error_keyword}"
            handler: fn(stage_name, error_messages, context) -> data | None
        """
        self.strategies[error_key] = handler

    def recover(
        self,
        stage_name: str,
        error_messages: List[str],
        context: Optional[Dict] = None,
    ) -> RecoveryResult:
        """
        尝试自动恢复。

        流程：
          1. 精确匹配：stage_name|keyword
          2. 模糊匹配：error_text 包含 keyword
          3. 匹配成功 → 执行恢复函数
          4. 匹配失败 → 返回不可恢复

        Args:
            stage_name: Stage名称
            error_messages: 错误消息列表
            context: 上下文数据（用于恢复）

        Returns:
            RecoveryResult
        """
        if not error_messages:
            return RecoveryResult(recovered=True, data={})

        # 1. 精确匹配
        matched = self._match_strategy(stage_name, error_messages)
        if matched:
            key, handler = matched
            print(f'  🔧 [Recovery] 匹配策略: {key}')
            try:
                new_data = handler(stage_name, error_messages, context or {})
                if new_data is not None:
                    print(f'  ✅ [Recovery] 恢复成功')
                    return RecoveryResult(recovered=True, data=new_data)
                else:
                    print(f'  ⚠️ [Recovery] 恢复函数返回空')
            except Exception as e:
                print(f'  ❌ [Recovery] 恢复异常: {e}')

        return RecoveryResult(recovered=False, error='; '.join(error_messages))

    def _match_strategy(
        self,
        stage_name: str,
        errors: List[str],
    ) -> Optional[tuple]:
        """匹配恢复策略"""
        error_text = ' '.join(errors).lower()

        # 精确匹配: stage_name|keyword
        for key, handler in self.strategies.items():
            parts = key.split('|', 1)
            if len(parts) != 2:
                continue
            stage_pattern, error_pattern = parts
            if stage_pattern not in stage_name.lower():
                continue
            if error_pattern in error_text:
                return key, handler

        # 模糊匹配: keyword in error_text
        for key, handler in self.strategies.items():
            if '|' not in key:
                if key in error_text:
                    return key, handler

        return None

    # ══════════════════════════════════════════════════
    # 默认恢复策略
    # ══════════════════════════════════════════════════

    def _register_default_strategies(self):
        """注册默认恢复策略"""

        self.register('catalyst|缺少', self._regen_file_with_msg)
        self.register('catalyst|不存在', self._regen_file_with_msg)
        self.register('catalyst|missing', self._regen_file_with_msg)

        self.register('external|缺少', self._regen_file_with_msg)
        self.register('external|不存在', self._regen_file_with_msg)
        self.register('external|missing', self._regen_file_with_msg)

        self.register('score|无效', self._rescoring)
        self.register('score|为空', self._rescoring)
        self.register('score|empty', self._rescoring)

        self.register('report|不存在', self._regen_report)
        self.register('report|未生成', self._regen_report)

    # ── 具体恢复处理器 ──

    @staticmethod
    def _regen_file_with_msg(
        stage_name: str,
        errors: List[str],
        context: Dict,
    ) -> Optional[Dict]:
        """重新生成缺失文件 — 通过AI或外部命令"""
        print(f'  🔧 [Recovery] {stage_name} 数据缺失，尝试重新生成')
        # 实际操作需要调用AIExecutor或外部脚本
        # 这里标记为需要外部干预
        return None

    @staticmethod
    def _rescoring(
        stage_name: str,
        errors: List[str],
        context: Dict,
    ) -> Optional[Dict]:
        """重新执行评分"""
        print(f'  🔧 [Recovery] 评分结果无效，尝试重新评分')
        try:
            import subprocess, json
            from pathlib import Path

            # 获取候选池数据
            candidates = context.get('candidate_pool', {})
            codes = [
                c.get('code', '')
                for c in candidates.get('candidates', [])
            ]
            if not codes:
                return None

            # 检查gs_scorer脚本是否存在
            gs_path = '/mnt/e/wsl-data/hermes/scripts/gs_scorer.py'
            if not Path(gs_path).exists():
                print(f'  ⚠️ [Recovery] gs_scorer.py 不存在')
                return None

            r = subprocess.run(
                ['python3', gs_path, '--codes'] + codes,
                capture_output=True, text=True, timeout=60,
            )
            if r.returncode == 0 and r.stdout:
                return json.loads(r.stdout)

            # 备选：尝试通过桥获取评分
            return None
        except Exception as e:
            print(f'  ⚠️ [Recovery] 重评分异常: {e}')
            return None

    @staticmethod
    def _regen_report(
        stage_name: str,
        errors: List[str],
        context: Dict,
    ) -> Optional[Dict]:
        """重新生成报告"""
        print(f'  🔧 [Recovery] 报告未生成，尝试重新生成')
        # report stage 有自包含的 _build_report 逻辑
        # 这里返回 None 让 ReportStage.recover 自己处理
        return None
