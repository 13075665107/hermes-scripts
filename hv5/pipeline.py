#!/usr/bin/env python3
"""
H-v5 Engine — 选股执行引擎 v2.0

入口文件: Controller 控制流程，AI 仅作 Executor
v2.0 改进:
  - 异常处理死区修复
  - 明确的退出码: 0=成功 1=Gate阻断 2=部分完成 3=系统错误
  - 配置层集成（config.py）
  - 旧版 .pyc 兼容（旧接口仍然工作）

用法:
  python3 pipeline.py                         # 完整执行
  python3 pipeline.py --resume sentiment      # 断点恢复
  python3 pipeline.py --state                 # 查看状态
  python3 pipeline.py --ledger                # 查看账本
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime

ENGINE_DIR = Path(__file__).parent
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(ENGINE_DIR / 'core'))
sys.path.insert(0, str(ENGINE_DIR / 'ai'))
sys.path.insert(0, str(ENGINE_DIR / 'stages'))

from core.config import CFG
from core.controller import PipelineController, PipelineAborted, PipelineSystemError
from core.artifact_store import ArtifactStore
from core.execution_ledger import ExecutionLedger
from stages.stage_tool_check import ToolCheckStage
from stages.stage_knowledge import KnowledgeLinkStage
from stages.stage_macro import MacroStage
from stages.stage_sentiment import SentimentStage
from stages.stage_limit_up import LimitUpStage
from stages.stage_sector import SectorStage
from stages.stage_screener import ScreenerStage
from stages.stage_catalyst import CatalystStage
from stages.stage_dark_pool import DarkPoolStage
from stages.stage_cross_verify import CrossVerifyStage
from stages.stage_external import ExternalStage
from stages.stage_external_picks import ExternalPicksStage
from stages.stage_micro_structure import MicroStructureStage
from stages.stage_scoring import ScoringStage
from stages.stage_report import ReportStage
from stages.stage_factor_collect import FactorCollectStage
from stages.stage_factor_analyze import FactorAnalyzeStage


def build_pipeline() -> PipelineController:
    """构建完整的15-Stage Pipeline v2.0"""
    controller = PipelineController(str(ENGINE_DIR))

    # Stage 1-15: 按依赖顺序注册
    stage_order = [
        ToolCheckStage(),          # 工具预检
        KnowledgeLinkStage(),       # 知识库联动
        MacroStage(),              # 宏观环境
        SentimentStage(),          # 市场情绪 + GS L1
        LimitUpStage(),            # 连板梯队
        SectorStage(),             # 板块梯队
        MicroStructureStage(),     # 微观结构
        ScreenerStage(),           # 候选筛选 + 六类分类
        ExternalPicksStage(),      # 外部荐股注入
        CatalystStage(),           # 催化剂评分
        DarkPoolStage(),           # 暗盘分析
        CrossVerifyStage(),        # 五源交叉验证
        ExternalStage(),           # 外部数据注入
        ScoringStage(),            # gs_scorer评分
        ReportStage(),             # 最终报告
        FactorCollectStage(),      # Factor Lab 数据采集
        FactorAnalyzeStage(),      # Factor Lab 每日回测
    ]

    for stage in stage_order:
        controller.register_stage(stage)

    return controller


def clean_dynamic_artifacts():
    """每次选股前清除动态数据缓存，仅保留工具状态和当日知识库"""
    artifacts_dir = ENGINE_DIR / 'artifacts'
    if not artifacts_dir.exists():
        return

    keep = {'tool_check.json'}  # 基础设施状态始终保留

    # knowledge_link 每天保留一次，隔天清除
    kl_file = artifacts_dir / 'knowledge_link.json'
    if kl_file.exists():
        mod_time = datetime.fromtimestamp(kl_file.stat().st_mtime)
        if mod_time.date() == datetime.now().date():
            keep.add('knowledge_link.json')

    for f in artifacts_dir.glob('*.json'):
        name = f.name
        # 跳过索引文件
        if name.startswith('.'):
            continue
        if name not in keep:
            f.unlink()
            print(f'  🧹 清除缓存: {f.name}')


def show_state():
    """显示Pipeline状态"""
    store = ArtifactStore(str(ENGINE_DIR / 'artifacts'))
    completed = store.get_completed_stages()
    artifacts = store.list_artifacts()
    print(f'已完成Stage: {completed}')
    print(f'已有成果: {list(artifacts.keys())}')
    return 0


def show_ledger():
    """显示执行账本"""
    ledger = ExecutionLedger(str(ENGINE_DIR / 'data'))
    data = ledger.load(datetime.now().strftime('%Y%m%d'))
    if data:
        last_run = data.get('records', {})
        summary = data.get('summary', {})
        print(f'上次执行: {data.get("pipeline_started_at", "N/A")}')
        print(f'完成Stage: {summary.get("stages_completed", 0)}')
        print(f'失败Stage: {summary.get("stages_failed", 0)}')
        print(f'总耗时: {summary.get("total_duration_sec", 0)}s')
        return 0
    print('无执行记录')
    return 0


def rename_report_with_time():
    """
    报告重命名：加小时防止同天覆盖，方便复盘。
    在Pipeline成功后被调用。
    """
    report_file = ENGINE_DIR / 'artifacts' / 'report.json'
    if not report_file.exists():
        return

    try:
        data = json.loads(report_file.read_text(encoding='utf-8'))
        old_path = Path(data.get('report_path', ''))
        if not old_path.exists():
            return

        now = datetime.now()
        new_name = old_path.stem.replace(
            f'_{now.strftime("%Y%m%d")}',
            f'_{now.strftime("%Y%m%d")}_{now.strftime("%H%M")}',
        )
        new_path = old_path.with_name(new_name + old_path.suffix)
        old_path.rename(new_path)
        data['report_path'] = str(new_path)
        report_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        print(f'\n📄 报告已保存: {new_path}')

        # 回测记录也同步更名为带时间的
        backtest_file = Path(data.get('backtest_path', ''))
        if backtest_file and backtest_file.exists():
            bt_new = backtest_file.with_name(
                backtest_file.stem.replace(
                    f'rec_{now.strftime("%Y%m%d")}',
                    f'rec_{now.strftime("%Y%m%d")}_{now.strftime("%H%M")}',
                ) + backtest_file.suffix
            )
            backtest_file.rename(bt_new)
            print(f'📊 回测已保存: {bt_new}')
    except (json.JSONDecodeError, OSError) as e:
        print(f'  ⚠️ 报告重命名失败: {e}')


def main() -> int:
    """
    主入口。

    Returns:
        退出码:
          0 = 成功
          1 = Gate阻断（风控触发）
          2 = 部分完成
          3 = 系统错误
    """
    args = sys.argv[1:]

    # ── 子命令：查看状态 ──
    if '--state' in args:
        return show_state()

    # ── 子命令：查看账本 ──
    if '--ledger' in args:
        return show_ledger()

    # ── 正常执行 Pipeline ──
    clean_dynamic_artifacts()
    pipeline = build_pipeline()

    # 断点恢复
    start_stage = None
    if '--resume' in args:
        idx = args.index('--resume')
        if idx + 1 < len(args):
            start_stage = args[idx + 1]
            print(f'从断点恢复: {start_stage}')

    # 仅运行单个Stage
    if '--stage' in args:
        idx = args.index('--stage')
        if idx + 1 < len(args):
            start_stage = args[idx + 1]
            print(f'仅运行Stage: {start_stage}')

    try:
        result = pipeline.run(start_stage=start_stage)

        # 报告重命名
        if result.success:
            rename_report_with_time()
            return CFG.EXIT_SUCCESS
        else:
            return CFG.EXIT_PARTIAL

    except PipelineAborted as e:
        print(f'\n⛔ Pipeline Gate阻断 (退出码={e.exit_code}): {e}')
        return e.exit_code

    except PipelineSystemError as e:
        print(f'\n💥 系统错误: {e}')
        return CFG.EXIT_SYSTEM_ERROR

    except Exception as e:
        import traceback
        print(f'\n💥 未处理异常: {type(e).__name__}: {e}')
        traceback.print_exc()
        return CFG.EXIT_SYSTEM_ERROR


if __name__ == '__main__':
    exit_code = main()
    sys.exit(exit_code)
