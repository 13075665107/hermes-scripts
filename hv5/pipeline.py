# Source Generated with Decompyle++
# File: pipeline.cpython-312.pyc (Python 3.12)

'''
H-v5 Engine — 选股执行引擎 v5.0
入口文件: Controller 控制流程，AI 仅作 Executor
用法:
  python3 pipeline.py                    # 完整执行
  python3 pipeline.py --resume sentiment  # 断点恢复
  python3 pipeline.py --state             # 查看状态
  python3 pipeline.py --ledger            # 查看账本
'''
import sys
import os
from pathlib import Path
from datetime import datetime
ENGINE_DIR = Path(__file__).parent
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(ENGINE_DIR / 'core'))
sys.path.insert(0, str(ENGINE_DIR / 'ai'))
sys.path.insert(0, str(ENGINE_DIR / 'stages'))
from core.controller import PipelineController, PipelineAborted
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

def build_pipeline():
    '''构建完整的10-Stage Pipeline'''
    controller = PipelineController(str(ENGINE_DIR))
    controller.register_stage(ToolCheckStage())
    controller.register_stage(KnowledgeLinkStage())
    controller.register_stage(MacroStage())
    controller.register_stage(SentimentStage())
    controller.register_stage(LimitUpStage())
    controller.register_stage(SectorStage())
    controller.register_stage(MicroStructureStage())
    controller.register_stage(ScreenerStage())
    controller.register_stage(ExternalPicksStage())
    controller.register_stage(CatalystStage())
    controller.register_stage(DarkPoolStage())
    controller.register_stage(CrossVerifyStage())
    controller.register_stage(ExternalStage())
    controller.register_stage(ScoringStage())
    controller.register_stage(ReportStage())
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
        from datetime import date
        mod_time = datetime.fromtimestamp(kl_file.stat().st_mtime)
        if mod_time.date() == date.today():
            keep.add('knowledge_link.json')
    
    for f in artifacts_dir.glob('*.json'):
        if f.name not in keep:
            f.unlink()
            print(f'  🧹 清除缓存: {f.name}')


def main():
    args = sys.argv[1:]
    if '--state' in args:
        store = ArtifactStore(str(ENGINE_DIR / 'artifacts'))
        completed = store.get_completed_stages()
        print(f'''已完成Stage: {completed}''')
        print(f'''已有成果: {list(store.list_artifacts().keys())}''')
        return None
    if '--ledger' in args:
        ledger = ExecutionLedger(str(ENGINE_DIR / 'data'))
        data = ledger.load(datetime.now().strftime('%Y%m%d'))
        if data:
            last_run = data.get('last_run', { })
            summary = last_run.get('summary', { })
            print(f'''上次执行: {last_run.get('pipeline_started_at', 'N/A')}''')
            print(f'''完成Stage: {summary.get('stages_completed', 0)}''')
            print(f'''失败Stage: {summary.get('stages_failed', 0)}''')
            print(f'''总耗时: {summary.get('total_duration_sec', 0)}s''')
            return None
        print('无执行记录')
        return None
    clean_dynamic_artifacts()
    pipeline = build_pipeline()
    start_stage = None
    if '--resume' in args:
        idx = args.index('--resume')
        if idx + 1 < len(args):
            start_stage = args[idx + 1]
            print(f'''从断点恢复: {start_stage}''')
    if '--stage' in args:
        idx = args.index('--stage')
        if idx + 1 < len(args):
            start_stage = args[idx + 1]
            print(f'''仅运行Stage: {start_stage}''')
    result = pipeline.run(start_stage = start_stage)
    
    # 报告重命名：加小时防止同天覆盖，方便复盘
    if result.success:
        report_file = ENGINE_DIR / 'artifacts' / 'report.json'
        if report_file.exists():
            import json
            data = json.loads(report_file.read_text(encoding='utf-8'))
            old_path = Path(data.get('report_path', ''))
            if old_path.exists():
                now = datetime.now()
                new_name = old_path.stem.replace(
                    f'_{now.strftime("%Y%m%d")}',
                    f'_{now.strftime("%Y%m%d")}_{now.strftime("%H%M")}'
                )
                new_path = old_path.with_name(new_name + old_path.suffix)
                old_path.rename(new_path)
                data['report_path'] = str(new_path)
                report_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
                print(f'\n📄 报告已保存: {new_path}')
                
                # 回测记录也同步更名为带时间的
                backtest_file = Path(data.get('backtest_path', ''))
                if backtest_file and backtest_file.exists():
                    bt_new = backtest_file.with_name(
                        backtest_file.stem.replace(
                            f'rec_{now.strftime("%Y%m%d")}',
                            f'rec_{now.strftime("%Y%m%d")}_{now.strftime("%H%M")}'
                        ) + backtest_file.suffix
                    )
                    backtest_file.rename(bt_new)
                    print(f'📊 回测已保存: {bt_new}')
            else:
                print(f'\n⚠️ 报告文件未生成')
    
    if result.success:
        sys.exit(0)
        return None
    print(f'''\nPipeline部分完成，最后错误: {result.errors}''')
    sys.exit(1)
    return None
    if None:
        pass
    if PipelineAborted:
        e = None
        print(f'''\n⛔ Pipeline终止: {e}''')
        sys.exit(1)
        e = None
        del e
        return None
        e = None
        del e
    if Exception:
        e = None
        print(f'''\n💥 未处理异常: {e}''')
        import traceback
        traceback.print_exc()
        sys.exit(1)
        e = None
        del e
        return None
        e = None
        del e

if __name__ == '__main__':
    main()
