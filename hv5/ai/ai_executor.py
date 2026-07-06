#!/usr/bin/env python3
"""
H-v5 Engine — AI执行器 v2.0

统一的AI调用接口。AI只负责执行单项分析任务，返回结构化JSON。
Controller调用AIExecutor，AIExecutor不接触流程控制。

v2.0 改进:
  - 支持真实模型注入（Ollama / CodeBuddy / 自定义）
  - 重试机制
  - Token统计
  - 多模型回退（主模型失败→降级模型）
"""

import json
import re
import subprocess
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class AIResult:
    """AI调用结果"""
    success: bool = False
    data: Optional[Dict[str, Any]] = None
    raw_response: str = ''
    tokens_used: int = 0
    error: str = ''
    model_used: str = ''
    duration_sec: float = 0.0


class AIExecutionError(Exception):
    """AI调用失败"""
    pass


class AIResponseParseError(Exception):
    """AI返回结果解析失败"""
    pass


class AIExecutor:
    """
    AI执行器 v2.0。

    被Controller调用，不拥有流程控制权。

    职责：
      1. 组装Prompt
      2. 调用模型
      3. 解析JSON
      4. 返回结构化数据

    默认使用Ollama本地模型（qwen3:8b），不回退远程API消耗积分。
    """

    def __init__(self):
        self.call_count = 0
        self.total_tokens = 0
        self.total_duration = 0.0

        # 模型函数链：依次尝试，失败后降级
        self._model_fns: list = []

        # 注册默认模型
        self._register_default_models()

    def set_model_fn(self, fn: Callable[[str], str]):
        """
        设置主模型调用函数（适配CodeBuddy环境）。

        Args:
            fn: 接收prompt字符串，返回响应字符串
        """
        # 插入到链首
        self._model_fns.insert(0, fn)

    def set_fallback_model_fn(self, fn: Callable[[str], str]):
        """设置降级模型调用函数"""
        self._model_fns.append(fn)

    def _register_default_models(self):
        """注册默认模型链"""
        # 默认1: Ollama本地模型
        self._model_fns.append(self._call_ollama)
        # 默认2: 简单占位（开发/测试用）
        self._model_fns.append(self._call_placeholder)

    # ══════════════════════════════════════════════════
    # 主执行接口
    # ══════════════════════════════════════════════════

    def execute(
        self,
        stage_name: str,
        prompt_template: str,
        context_data: Dict[str, Any],
        expect_json: bool = True,
    ) -> Dict[str, Any]:
        """
        执行一次AI分析任务。

        Args:
            stage_name: Stage名称
            prompt_template: Prompt模板（含{placeholder}）
            context_data: 上下文数据（填充模板变量）
            expect_json: 是否期望JSON响应

        Returns:
            结构化JSON dict（或空dict）

        Raises:
            AIExecutionError: 所有模型都失败
        """
        self.call_count += 1

        # 构建prompt
        prompt = self._build_prompt(prompt_template, context_data)

        # 依次尝试模型链
        last_error = ''
        for model_fn in self._model_fns:
            try:
                import time
                t0 = time.time()
                response = model_fn(prompt)
                duration = time.time() - t0

                if not response:
                    continue

                self.total_duration += duration

                if expect_json:
                    result = self._parse_response(response, stage_name)
                    if result is not None:
                        self.total_tokens += self._estimate_tokens(response)
                        return result
                else:
                    # 不解析JSON，直接返回文本
                    self.total_tokens += self._estimate_tokens(response)
                    return {'text': response, 'tokens': self._estimate_tokens(response)}

            except Exception as e:
                last_error = f'{type(e).__name__}: {e}'
                continue

        raise AIExecutionError(
            f'Stage {stage_name}: 所有模型调用失败. '
            f'最后错误: {last_error}'
        )

    # ══════════════════════════════════════════════════
    # Prompt构建
    # ══════════════════════════════════════════════════

    def _build_prompt(self, template: str, context: Dict) -> str:
        """填充模板变量"""
        result = template
        for key, value in context.items():
            placeholder = '{' + key + '}'
            if placeholder in result:
                if isinstance(value, (dict, list)):
                    value_str = json.dumps(value, ensure_ascii=False, indent=2)
                else:
                    value_str = str(value)
                result = result.replace(placeholder, value_str, 1)
        return result

    # ══════════════════════════════════════════════════
    # 模型调用
    # ══════════════════════════════════════════════════

    def _call_ollama(self, prompt: str) -> str:
        """调用Ollama本地模型"""
        try:
            r = subprocess.run(
                ['ollama', 'run', 'qwen3:8b', prompt],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
            raise AIExecutionError(
                f'Ollama返回码={r.returncode}: {r.stderr[:200]}'
            )
        except FileNotFoundError:
            raise AIExecutionError('Ollama未安装')
        except subprocess.TimeoutExpired:
            raise AIExecutionError('Ollama超时(120s)')

    def _call_placeholder(self, prompt: str) -> str:
        """占位模型 — 开发/测试用"""
        print(f'  ⚠️ [AIExecutor] 使用占位模型（无真实AI推理）')
        return json.dumps({
            'note': 'placeholder response',
            'data': {},
            'prompt_length': len(prompt),
        }, ensure_ascii=False)

    # ══════════════════════════════════════════════════
    # 响应解析
    # ══════════════════════════════════════════════════

    def _parse_response(self, response: str, stage_name: str) -> Optional[dict]:
        """从模型响应中提取JSON"""
        if not response:
            return None

        # 尝试直接解析
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass

        # 尝试从 ```json 块提取
        m = re.search(r'```(?:json)?\s*\n?([\s\S]*?)\n?```', response)
        if m:
            try:
                return json.loads(m.group(1).strip())
            except json.JSONDecodeError:
                pass

        # 尝试从最外层 {} 提取
        m = re.search(r'\{[\s\S]*\}', response)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass

        return None

    # ══════════════════════════════════════════════════
    # 统计
    # ══════════════════════════════════════════════════

    def get_stats(self) -> Dict[str, Any]:
        """获取调用统计"""
        return {
            'call_count': self.call_count,
            'total_tokens': self.total_tokens,
            'total_duration_sec': round(self.total_duration, 2),
        }

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """估算token数（中文字符≈2tokens）"""
        if not text:
            return 0
        return max(1, len(text) // 2)
