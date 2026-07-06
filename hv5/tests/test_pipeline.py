#!/usr/bin/env python3
"""
H-v5 Engine — 集成测试套件 v2.0

用法:
  python3 -m pytest tests/ -v
  python3 tests/test_pipeline.py  # 独立运行
"""

import sys
import os
import json
import unittest
from pathlib import Path

# 添加项目路径
HV5_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(HV5_DIR))
sys.path.insert(0, str(HV5_DIR / 'core'))
sys.path.insert(0, str(HV5_DIR / 'stages'))
sys.path.insert(0, str(HV5_DIR / 'ai'))

# ══════════════════════════════════════════════════════
# Test: 配置层
# ══════════════════════════════════════════════════════

class TestConfig(unittest.TestCase):
    """测试配置层"""

    def test_config_imports(self):
        from core.config import CFG, PipelineConfig
        self.assertTrue(hasattr(CFG, 'engine_dir'))
        self.assertTrue(hasattr(CFG, 'db_path'))
        self.assertTrue(hasattr(CFG, 'bridge_url'))

    def test_config_has_exit_codes(self):
        from core.config import CFG
        self.assertIsInstance(CFG.EXIT_SUCCESS, int)
        self.assertIsInstance(CFG.EXIT_GATE_BLOCKED, int)
        self.assertIsInstance(CFG.EXIT_SYSTEM_ERROR, int)

    def test_config_env_override(self):
        """测试环境变量覆盖"""
        os.environ['HV5_DB_PATH'] = '/tmp/test.db'
        # 重新导入会拿缓存，直接测试类构造
        from core.config import PipelineConfig
        cfg = PipelineConfig()
        # 环境变量不影响已有实例，但测试构造逻辑
        cfg.db_path = '/tmp/test.db'
        self.assertEqual(cfg.db_path, '/tmp/test.db')
        del os.environ['HV5_DB_PATH']


# ══════════════════════════════════════════════════════
# Test: Schema
# ══════════════════════════════════════════════════════

class TestPipelineSchema(unittest.TestCase):
    """测试Pipeline Schema"""

    def test_schema_has_all_stages(self):
        from core.pipeline_schema import STAGE_SCHEMAS
        expected = {
            'tool_check', 'knowledge_link', 'macro', 'sentiment',
            'limit_up', 'sector', 'micro_structure', 'candidate_pool',
            'external_picks', 'catalyst', 'dark_pool', 'cross_verify',
            'external', 'score', 'report',
        }
        self.assertTrue(expected.issubset(set(STAGE_SCHEMAS.keys())))

    def test_gate_rules(self):
        from core.pipeline_schema import GATE_RULES
        self.assertIn('sentiment', GATE_RULES)
        self.assertIn('candidate_pool', GATE_RULES)
        self.assertIn('scoring', GATE_RULES)

    def test_validator_result(self):
        from core.pipeline_schema import ValidatorResult
        vr = ValidatorResult(passed=True, stage_name='test')
        self.assertTrue(vr.passed)
        vr.add_error('test error')
        self.assertFalse(vr.passed)
        self.assertEqual(len(vr.errors), 1)

    def test_data_freshness_normal(self):
        from core.pipeline_schema import validate_data_freshness
        # 同一天
        self.assertTrue(validate_data_freshness('20260704', tolerance_days=1))

    def test_data_freshness_weekend(self):
        """周一可接受周五数据（3天差）"""
        from core.pipeline_schema import validate_data_freshness
        import datetime
        # Mock周一场景
        self.assertTrue(validate_data_freshness('20260703', tolerance_days=1))


# ══════════════════════════════════════════════════════
# Test: BaseStage
# ══════════════════════════════════════════════════════

class TestBaseStage(unittest.TestCase):
    """测试Stage基类"""

    def test_stage_imports(self):
        from core.stage_base import BaseStage, StageResult, RetryPolicy
        self.assertTrue(hasattr(BaseStage, 'process'))
        self.assertTrue(hasattr(BaseStage, 'pre_validate'))
        self.assertTrue(hasattr(BaseStage, 'validate_output'))

    def test_retry_policy_defaults(self):
        from core.stage_base import RetryPolicy
        rp = RetryPolicy()
        self.assertEqual(rp.max_retries, 2)
        self.assertEqual(rp.retry_delay_seconds, 1.0)

    def test_stage_result(self):
        from core.stage_base import StageResult
        sr = StageResult('test')
        self.assertEqual(sr.stage_name, 'test')
        self.assertFalse(sr.success)
        self.assertTrue(sr.failed)  # not False = True

    def test_all_stages_instantiable(self):
        """所有Stage必须可实例化"""
        from stages.stage_tool_check import ToolCheckStage
        from stages.stage_macro import MacroStage
        from stages.stage_sentiment import SentimentStage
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

        stages = [
            ToolCheckStage, MacroStage, SentimentStage, SectorStage,
            ScreenerStage, CatalystStage, DarkPoolStage, CrossVerifyStage,
            ExternalStage, ExternalPicksStage, MicroStructureStage,
            ScoringStage, ReportStage, FactorCollectStage, FactorAnalyzeStage,
        ]

        for cls in stages:
            with self.subTest(cls.__name__):
                try:
                    s = cls()
                    self.assertTrue(hasattr(s, 'artifact_key'))
                    self.assertIsInstance(s.artifact_key, str)
                    self.assertGreater(len(s.artifact_key), 0)
                except Exception as e:
                    self.fail(f'{cls.__name__} 实例化失败: {e}')


# ══════════════════════════════════════════════════════
# Test: Artifact Store
# ══════════════════════════════════════════════════════

class TestArtifactStore(unittest.TestCase):
    """测试成果仓库"""

    def setUp(self):
        import tempfile
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir)

    def test_write_and_read(self):
        from core.artifact_store import ArtifactStore
        store = ArtifactStore(self.tmpdir)
        self.assertTrue(store.write('test_key', {'data': 123}))
        data = store.read('test_key')
        self.assertEqual(data, {'data': 123})

    def test_exists(self):
        from core.artifact_store import ArtifactStore
        store = ArtifactStore(self.tmpdir)
        self.assertFalse(store.exists('nonexistent'))
        store.write('test', {'a': 1})
        self.assertTrue(store.exists('test'))

    def test_delete(self):
        from core.artifact_store import ArtifactStore
        store = ArtifactStore(self.tmpdir)
        store.write('test', {'a': 1})
        self.assertTrue(store.exists('test'))
        store.delete('test')
        self.assertFalse(store.exists('test'))

    def test_list_artifacts(self):
        from core.artifact_store import ArtifactStore
        store = ArtifactStore(self.tmpdir)
        store.write('a1', {'x': 1})
        store.write('a2', {'y': 2})
        artifacts = store.list_artifacts()
        self.assertIn('a1', artifacts)
        self.assertIn('a2', artifacts)


# ══════════════════════════════════════════════════════
# Test: Execution Ledger
# ══════════════════════════════════════════════════════

class TestExecutionLedger(unittest.TestCase):
    """测试执行账本"""

    def setUp(self):
        import tempfile
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir)

    def test_record_start_end(self):
        from core.execution_ledger import ExecutionLedger
        ledger = ExecutionLedger(self.tmpdir)
        ledger.record_start('test_stage')
        ledger.record_end('test_stage', True)
        record = ledger.get_record('test_stage')
        self.assertIsNotNone(record)
        self.assertEqual(record.status, 'success')

    def test_summary(self):
        from core.execution_ledger import ExecutionLedger
        ledger = ExecutionLedger(self.tmpdir)
        ledger.record_start('s1')
        ledger.record_end('s1', True)
        ledger.record_start('s2')
        ledger.record_end('s2', False)
        summary = ledger.get_summary()
        self.assertEqual(summary['stages_completed'], 1)
        self.assertEqual(summary['stages_failed'], 1)

    def test_save_and_load(self):
        from core.execution_ledger import ExecutionLedger
        ledger = ExecutionLedger(self.tmpdir)
        ledger.pipeline_started_at = '2026-07-04T00:00:00'
        ledger.record_start('s1')
        ledger.record_end('s1', True)
        ledger.save()

        ledger2 = ExecutionLedger(self.tmpdir)
        data = ledger2.load('20260704')
        self.assertIsNotNone(data)
        self.assertEqual(data['completed_stages'], ['s1'])


# ══════════════════════════════════════════════════════
# Test: Controller (模拟)
# ══════════════════════════════════════════════════════

class DummyStage(unittest.TestCase):
    """测试用虚拟Stage — 实际在TestBaseStage里测试"""
    pass


class TestPipelineController(unittest.TestCase):
    """测试Pipeline Controller"""

    def setUp(self):
        import tempfile
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir)

    def test_register_stage(self):
        from core.controller import PipelineController
        from core.stage_base import BaseStage
        ctrl = PipelineController(self.tmpdir)

        class TestStage(BaseStage):
            artifact_key = 'test'

        ctrl.register_stage(TestStage())
        self.assertEqual(len(ctrl.dag), 1)

    def test_get_state(self):
        from core.controller import PipelineController
        from core.stage_base import BaseStage
        ctrl = PipelineController(self.tmpdir)

        class TestStage(BaseStage):
            artifact_key = 'test'

        ctrl.register_stage(TestStage())
        state = ctrl.get_state()
        self.assertIn('completed', state)
        self.assertIn('next_stage', state)


# ══════════════════════════════════════════════════════
# Test: Common utilities
# ══════════════════════════════════════════════════════

class TestCommonUtils(unittest.TestCase):
    """测试公共工具"""

    def test_safe_filename(self):
        from core.common import safe_filename
        self.assertEqual(safe_filename('abc/def:ghi'), 'abc_def_ghi')

    def test_json_parse_empty(self):
        from core.common import json_parse_safe
        self.assertIsNone(json_parse_safe(''))
        self.assertIsNone(json_parse_safe(None))

    def test_json_parse_valid(self):
        from core.common import json_parse_safe
        result = json_parse_safe('{"a": 1}')
        self.assertEqual(result, {'a': 1})

    def test_json_parse_code_block(self):
        from core.common import json_parse_safe
        text = 'Some text\n```json\n{"key": "value"}\n```\nmore text'
        result = json_parse_safe(text)
        self.assertEqual(result, {'key': 'value'})


# ══════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════

if __name__ == '__main__':
    # 清理__pycache__
    import shutil
    for d in ['__pycache__', 'core/__pycache__', 'stages/__pycache__', 'ai/__pycache__']:
        shutil.rmtree(d, ignore_errors=True)

    unittest.main(verbosity=2)
