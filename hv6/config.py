# Source Generated with Decompyle++
# File: config.cpython-312.pyc (Python 3.12)

'''
Factor Lab H-v6 全局配置
'''
import os
from pathlib import Path
DATA_DIR = Path('/mnt/e/CodeBuddywork/data')
DB_PATH = DATA_DIR / 'factorlab.db'
TDX_DB_PATH = Path('/mnt/e/ai-shared-vault/stock-data/tdx_kline.db')
HV5_ARTIFACTS = Path('/mnt/e/CodeBuddywork/hv5/artifacts')
SCORE_JSON = HV5_ARTIFACTS / 'score.json'
REC_DIR = DATA_DIR
REPORT_DIR = Path('/mnt/e/CodeBuddywork/reports')
FACTOR_NAMES = {
    'F22_turning': '拐点信号',
    'F23_three_q': '投资三问',
    'F24_darkpool': '暗盘',
    'F25_ultra': '超短线适配',
    'F26_position_bonus': '低位加分',
    'F27_bidding': '竞价强度',
    'F28_seal': '封单质量',
    'F29_chips': '筹码集中',
    'F30_float_cap': '流通盘',
    'F31_expectation': '预期差',
    'F32_catalyst': '事件催化',
    'LS': '龙头强度' }
FACTOR_KEYS = list(FACTOR_NAMES.keys())
DEFAULT_LOOKBACK = 60
DEFAULT_HORIZON = 't3'
HIGH_THRESHOLD = 4
LOW_THRESHOLD = 1
BOOTSTRAP_ITERATIONS = 1000
SPREAD_DEGRADATION_THRESHOLD = 5
WEIGHT_DECAY_FACTOR = 0.7
WEIGHT_BOOST_FACTOR = 1.15
MAX_FACTOR_WEIGHT = 40
os.makedirs(DATA_DIR, exist_ok = True)
os.makedirs(REPORT_DIR, exist_ok = True)
