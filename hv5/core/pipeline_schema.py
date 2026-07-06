#!/usr/bin/env python3
"""
H-v5 Engine — 统一Schema注册中心 v2.0
所有Stage的Schema + Validator规则 + 依赖声明 集中管理。

v2.0 改进:
  - 每个Stage声明 dependencies + optional_dependencies
  - validate_json_structure() 返回详细错误
  - 数据新鲜度校验增加周末/节假日判断
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime, date


# ══════════════════════════════════════════════════════
# 基础数据类型
# ══════════════════════════════════════════════════════

@dataclass
class ValidatorResult:
    """校验结果"""
    passed: bool = True
    stage_name: str = ''
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    recoverable: bool = False

    def add_error(self, msg: str, recoverable: bool = True):
        self.passed = False
        self.errors.append(msg)
        if recoverable:
            self.recoverable = True

    def add_warning(self, msg: str):
        self.warnings.append(msg)


@dataclass
class StageSchema:
    """单个Stage的Schema定义"""
    description: str = ''
    required_fields: List[str] = field(default_factory=list)
    critical_fields: List[str] = field(default_factory=list)
    optional_fields: List[str] = field(default_factory=list)
    gate_rule: str = ''

    # v2.0: 依赖声明
    dependencies: List[str] = field(default_factory=list)
    optional_dependencies: List[str] = field(default_factory=list)


# ══════════════════════════════════════════════════════
# Stage Schema 配置
# ══════════════════════════════════════════════════════

def _build_schemas() -> Dict[str, StageSchema]:
    """构建所有Stage的Schema — 集中管理，方便维护"""
    S = StageSchema
    return {
        'tool_check': S(
            description='工具预检 + 数据日期校验 + 数据闸门',
            required_fields=['tdx_api', 'tdx_sqlite', 'iwencai',
                            'miaoxiang', 'kline_pattern', 'gs_scorer',
                            'data_date', 'data_fresh_ok',
                            'is_trading_day', 'data_gate_ok'],
            critical_fields=['tdx_sqlite', 'data_gate_ok', 'data_fresh_ok'],
            gate_rule='data_gate_ok=false→terminate; 2+ critical failed→terminate',
            dependencies=[],
        ),
        'knowledge_link': S(
            description='知识库联动：扫描Obsidian笔记提取主线/观点/风险',
            required_fields=['note_count', 'hot_themes', 'summary'],
            optional_fields=['teacher_opinions', 'risk_warnings'],
            gate_rule='no notes found → warn but continue',
            dependencies=['tool_check'],
        ),
        'macro': S(
            description='宏观环境 + 事件日历',
            required_fields=['macro_orientation', 'key_events'],
            optional_fields=['cpi', 'pmi', 'm2', 'social_financing'],
            gate_rule='all required None → warn but continue',
            dependencies=['tool_check'],
        ),
        'sentiment': S(
            description='市场情绪 + GS L1投票',
            required_fields=['phase', 'limit_up_count', 'limit_down_count',
                            'blowup_rate', 'L1_grade', 'L1_factors'],
            critical_fields=['phase', 'L1_grade', 'limit_up_count'],
            gate_rule='L1=S → terminate; any critical None → terminate',
            dependencies=['tool_check'],
        ),
        'limit_up': S(
            description='连板梯队 + 市场风格识别',
            required_fields=['max_board_height', 'max_board_code',
                            'board_2_count', 'board_3_count',
                            'board_4plus_count', 'first_board_count',
                            'ladder_health', 'market_style'],
            optional_fields=['leader_broken_warning'],
            gate_rule='all required None → warn but continue',
            dependencies=['sentiment'],
        ),
        'sector': S(
            description='板块梯队 + 真假轮动验证',
            required_fields=['sectors_T0', 'sectors_T1_plus',
                            'sectors_T1', 'sector_capital_flow'],
            critical_fields=['sectors_T0'],
            optional_fields=['rotation_verification'],
            gate_rule='sectors_T0 empty → warn but continue',
            dependencies=['sentiment'],
        ),
        'micro_structure': S(
            description='市场微观结构：连板梯队+板块扩散+资金方向',
            required_fields=['micro_score', 'regime', 'ladder_quality',
                            'diffusion', 'breakout_stage',
                            'low_breakout_potential'],
            gate_rule='score < 5 → warn',
            dependencies=['limit_up', 'sector'],
        ),
        'candidate_pool': S(
            description='候选筛选 + 六类分类',
            required_fields=['candidates', 'total_count', 'by_type'],
            critical_fields=['candidates', 'total_count'],
            gate_rule='total_count < 5 → terminate',
            dependencies=['sentiment', 'sector', 'macro'],
        ),
        'external_picks': S(
            description='外部荐股注入',
            required_fields=['picks', 'total', 'merged_count'],
            gate_rule='no picks → warn but continue',
            dependencies=['candidate_pool'],
        ),
        'catalyst': S(
            description='催化剂评分',
            required_fields=['catalyst_scores', 'updated_at'],
            critical_fields=['catalyst_scores'],
            gate_rule='file missing → recover → regenerate; fail → terminate',
            dependencies=['candidate_pool'],
        ),
        'dark_pool': S(
            description='暗盘分析：主力vs散户背离 四种场景判断',
            required_fields=['dark_pool_signals', 'summary'],
            optional_fields=['top_signal'],
            gate_rule='no data → warn but continue',
            dependencies=['candidate_pool'],
        ),
        'cross_verify': S(
            description='5源交叉验证',
            required_fields=['verification', 'verified_count', 'warning_count'],
            gate_rule='warnings > 5 → mark but continue',
            dependencies=['candidate_pool'],
        ),
        'external': S(
            description='外部数据批量注入',
            required_fields=['external_data', 'completeness'],
            gate_rule='missing fields → recover → retry; fail → continue',
            dependencies=['candidate_pool'],
        ),
        'score': S(
            description='gs_scorer.py 评分结果',
            required_fields=['results', 'scored_count'],
            critical_fields=['results', 'scored_count'],
            gate_rule='no valid results → terminate',
            dependencies=['candidate_pool', 'catalyst', 'external'],
        ),
        'report': S(
            description='最终MD报告',
            required_fields=['report_path', 'report_size', 'generated_at'],
            critical_fields=['report_path', 'report_size'],
            gate_rule='report not generated → recover → regenerate',
            dependencies=['score', 'sentiment', 'macro', 'sector',
                         'candidate_pool', 'limit_up', 'micro_structure',
                         'catalyst', 'dark_pool'],
        ),
    }


STAGE_SCHEMAS = _build_schemas()


# ══════════════════════════════════════════════════════
# Gate 规则 — 策略级门禁
# ══════════════════════════════════════════════════════

GATE_RULES: Dict[str, Dict[str, Any]] = {
    'tool_check': {
        'min_critical_pass': 2,
        'on_failure': 'terminate',
        'message_template': '工具预检未通过: {failed_tools}',
    },
    'macro': {
        'on_failure': 'continue',
        'message_template': '宏观数据获取不完整，继续执行但标注⚠️',
    },
    'sentiment': {
        'l1_s_block': True,
        'on_l1_s': 'terminate_with_message',
        'l1_s_message': 'GS L1=S → 大盘风控触发，不开新仓。Pipeline终止。',
    },
    'sector': {
        'min_t0_sectors': 1,
        'on_no_t0': 'continue',
        'message_template': 'T0板块为空（可能盘后数据延迟），继续执行但标注⚠️',
    },
    'candidate_pool': {
        'min_candidates': 5,
        'on_insufficient': 'terminate',
        'message_template': '候选池不足，仅{cnt}只，少于5只最低要求。',
    },
    'scoring': {
        'min_scored': 1,
        'on_insufficient': 'terminate',
        'message_template': 'gs_scorer未返回任何有效评分结果。',
    },
}


# ══════════════════════════════════════════════════════
# 校验函数
# ══════════════════════════════════════════════════════

def validate_json_structure(
    data: Any,
    schema: Dict[str, Any],
    stage_name: str,
) -> ValidatorResult:
    """
    根据Schema验证JSON结构。

    Args:
        data: 待验证数据
        schema: Schema dict（至少含 required_fields）
        stage_name: Stage名

    Returns:
        ValidatorResult
    """
    result = ValidatorResult(passed=True, stage_name=stage_name)

    if not isinstance(data, dict):
        result.add_error(f'{stage_name}: 输出不是dict', recoverable=False)
        return result

    required = schema.get('required_fields', [])
    critical = schema.get('critical_fields', [])
    optional = schema.get('optional_fields', [])

    for field_name in required:
        if field_name not in data:
            is_critical = field_name in critical
            if is_critical:
                result.add_error(
                    f'{stage_name}: 缺少关键字段 {field_name}',
                    recoverable=False,
                )
            else:
                result.add_warning(f'{stage_name}: 缺少字段 {field_name}')

    for field_name in required + optional:
        if field_name in data and data[field_name] is None:
            is_critical = field_name in critical
            if is_critical:
                result.add_error(
                    f'{stage_name}: 关键字段 {field_name} 为None',
                    recoverable=False,
                )
            else:
                result.add_warning(f'{stage_name}: 字段 {field_name} 为None')

    return result


def validate_data_freshness(data_date: Any, tolerance_days: int = 1) -> bool:
    """
    检查数据日期是否新鲜。

    考虑周末/节假日：如果今天是周一，周五的数据(=3天前)也算新鲜。

    Args:
        data_date: 数据日期 (YYYYMMDD 或 YYYY-MM-DD)
        tolerance_days: 容忍天数（默认1天，考虑周末=3天）

    Returns:
        bool
    """
    try:
        d_str = str(data_date).replace('-', '')
        data_dt = date(int(d_str[:4]), int(d_str[4:6]), int(d_str[6:8]))
        today = date.today()
        diff = (today - data_dt).days

        # 周一允许周五数据 (3天差)
        if today.weekday() == 0 and diff <= 3:
            return True

        return diff <= tolerance_days
    except (ValueError, TypeError, IndexError):
        return False


# ══════════════════════════════════════════════════════
# Pipeline 状态 Schema
# ══════════════════════════════════════════════════════

PIPELINE_STATE_SCHEMA: Dict[str, Any] = {
    'required_fields': [
        'current_stage', 'completed_stages', 'started_at', 'updated_at',
    ],
    'format': {
        'current_stage': 'str',
        'completed_stages': ['str'],
        'failed_stage': 'str | None',
        'error_message': 'str | None',
        'started_at': 'ISO8601',
        'updated_at': 'ISO8601',
        'data_date': 'YYYYMMDD',
    },
}
