#!/usr/bin/env python3
"""
H-v5 Engine — 公共工具模块 v2.0

集中管理所有Stage共用的工具函数，消除14个Stage的重复代码。

提供：
  - run_subprocess() — 标准化子进程调用
  - json_parse_safe() — 安全JSON解析
  - CachedSQLite — SQLite连接池
  - StockNameCache — 股票名称缓存
  - safe_filename() — 文件名安全化
  - get_iwencai_api_key() — API密钥加载
  - progress() — 进度打印

Stage从.pyc转.py后，统一使用此模块。
"""

import subprocess
import json
import sqlite3
import re
import os
from pathlib import Path
from typing import Dict, List, Any, Optional, Union
from datetime import datetime
from functools import lru_cache
from core.config import CFG


# ══════════════════════════════════════════════════════
# 子进程工具
# ══════════════════════════════════════════════════════

def run_subprocess(
    cmd: List[str],
    timeout: Optional[int] = None,
    max_output: int = 10000,
    label: str = '',
) -> dict:
    """
    标准化子进程调用。

    Args:
        cmd: 命令列表
        timeout: 超时秒数（默认 CFG.subprocess_timeout）
        max_output: stdout截断长度
        label: 日志标签

    Returns:
        {'ok': bool, 'stdout': str, 'stderr': str}
    """
    timeout = timeout or CFG.subprocess_timeout
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        ok = r.returncode == 0 and len(r.stdout) > 50
        if label:
            status = '✅' if ok else '❌'
            print(f'  {status} [{label}] 返回码={r.returncode}, '
                  f'输出={len(r.stdout)}字符')
        return {
            'ok': ok,
            'stdout': r.stdout[:max_output],
            'stderr': r.stderr[:500],
        }
    except subprocess.TimeoutExpired:
        if label:
            print(f'  ⏰ [{label}] 超时 ({timeout}s)')
        return {'ok': False, 'stdout': '', 'stderr': 'timeout'}
    except FileNotFoundError:
        if label:
            print(f'  ❌ [{label}] 命令不存在: {cmd[0]}')
        return {'ok': False, 'stdout': '', 'stderr': 'not found'}
    except OSError as e:
        if label:
            print(f'  ❌ [{label}] 系统错误: {e}')
        return {'ok': False, 'stdout': '', 'stderr': str(e)}


def run_python_script(script_path: str, args: List[str],
                      timeout: Optional[int] = None,
                      label: str = '') -> dict:
    """快捷运行Python脚本。"""
    return run_subprocess(
        ['python3', script_path] + args,
        timeout=timeout,
        label=label or Path(script_path).stem,
    )


# ══════════════════════════════════════════════════════
# JSON 工具
# ══════════════════════════════════════════════════════

def json_parse_safe(text: str) -> Optional[Any]:
    """
    安全解析JSON，支持从 ```json ``` 块中提取。

    Returns:
        解析后的数据，失败返回None
    """
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试从 ```json ``` 代码块提取
    m = re.search(r'```(?:json)?\s*\n?([\s\S]*?)\n?```', text)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 尝试提取最外层 {}
    m = re.search(r'\{[\s\S]*\}', text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass

    return None


# ══════════════════════════════════════════════════════
# SQLite 工具
# ══════════════════════════════════════════════════════

class CachedSQLite:
    """
    SQLite连接池（进程级单例）。

    用法:
        db = CachedSQLite()
        rows = db.query('SELECT * FROM stocks LIMIT 5')
    """

    _instances: Dict[str, sqlite3.Connection] = {}

    def __init__(self, db_path: str = ''):
        self.db_path = db_path or CFG.db_path

    @property
    def conn(self) -> sqlite3.Connection:
        if self.db_path not in self._instances:
            self._instances[self.db_path] = sqlite3.connect(self.db_path)
        return self._instances[self.db_path]

    def query(self, sql: str, params: tuple = ()) -> List[tuple]:
        """执行查询，返回所有行"""
        try:
            return self.conn.execute(sql, params).fetchall()
        except sqlite3.Error as e:
            print(f'  ⚠️ SQLite查询失败: {e}')
            return []

    def query_one(self, sql: str, params: tuple = ()) -> Optional[tuple]:
        """执行查询，返回第一行"""
        try:
            rows = self.conn.execute(sql, params).fetchone()
            return rows
        except sqlite3.Error as e:
            print(f'  ⚠️ SQLite查询失败: {e}')
            return None

    def close(self):
        """关闭连接"""
        if self.db_path in self._instances:
            self._instances[self.db_path].close()
            del self._instances[self.db_path]

    @classmethod
    def close_all(cls):
        """关闭所有连接"""
        for path, conn in cls._instances.items():
            conn.close()
        cls._instances.clear()


# ══════════════════════════════════════════════════════
# 股票名称缓存
# ══════════════════════════════════════════════════════

class StockNameCache:
    """
    股票名称缓存（从SQLite stocks表加载）。

    用法:
        names = StockNameCache()
        name = names.get('600519')  # → '贵州茅台'
    """

    def __init__(self, db_path: str = ''):
        self.db = CachedSQLite(db_path)
        self._cache: Dict[str, str] = {}
        self._loaded = False

    def _ensure_loaded(self):
        if self._loaded:
            return
        rows = self.db.query(
            "SELECT code, name FROM stocks WHERE code LIKE '%%'"
        )
        for code, name in rows:
            if isinstance(code, str) and isinstance(name, str):
                self._cache[code.strip()] = name.strip()
        self._loaded = True
        print(f'  📇 股票名称缓存: {len(self._cache)}只')

    def get(self, code: str) -> str:
        self._ensure_loaded()
        return self._cache.get(code, code)

    def is_st(self, code: str) -> bool:
        """判断是否ST/*ST股票"""
        name = self.get(code)
        return 'ST' in name or '*ST' in name

    def batch_get(self, codes: List[str]) -> Dict[str, str]:
        """批量获取股票名称"""
        self._ensure_loaded()
        return {c: self._cache.get(c, c) for c in codes}


# ══════════════════════════════════════════════════════
# API密钥工具
# ══════════════════════════════════════════════════════

def get_iwencai_api_key() -> Optional[str]:
    """获取iWenCai API密钥"""
    candidate_paths = [
        '/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/99-暗盘/凭证/API密钥总表.md',
        '/mnt/e/wsl-data/hermes/credentials/iwencai_key.txt',
        '/mnt/e/wsl-data/hermes/local/etc/iwencai.key',
    ]
    for path_str in candidate_paths:
        path = Path(path_str)
        if path.exists():
            try:
                text = path.read_text(encoding='utf-8')
                m = re.search(r'iwen[ck]ai.*?[\'"]?([a-zA-Z0-9]{20,})[\'"]?',
                              text, re.IGNORECASE)
                if m:
                    return m.group(1)
                # 尝试直接读取文件内容（如果是纯文本key文件）
                for line in text.splitlines():
                    line = line.strip()
                    if line and not line.startswith('#') and len(line) > 20:
                        return line
            except OSError:
                continue
    return None


def get_mx_api_key() -> Optional[str]:
    """获取妙想API密钥"""
    # 尝试从环境变量获取
    api_key = os.environ.get('MX_API_KEY', '')
    if api_key:
        return api_key
    # 尝试从文件获取
    key_paths = [
        '/mnt/e/ai-shared-vault/skills/mx-skills/mx-finance-search/config.json',
    ]
    for path_str in key_paths:
        path = Path(path_str)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                return data.get('api_key', '') or data.get('key', '')
            except (json.JSONDecodeError, OSError):
                continue
    return None


# ══════════════════════════════════════════════════════
# 文件工具
# ══════════════════════════════════════════════════════

def safe_filename(text: str, max_len: int = 100) -> str:
    """生成安全的文件名"""
    safe = re.sub(r'[<>:"/\\|?*]', '_', text)
    safe = re.sub(r'\s+', '_', safe)
    return safe[:max_len]


def ensure_dir(path: Union[str, Path]) -> Path:
    """确保目录存在"""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


# ══════════════════════════════════════════════════════
# 进度输出
# ══════════════════════════════════════════════════════

def progress(stage: str, msg: str, emoji: str = '•'):
    """统一进度输出"""
    print(f'  {emoji} [{stage}] {msg}')


def progress_ok(stage: str, msg: str):
    progress(stage, msg, '✅')


def progress_warn(stage: str, msg: str):
    progress(stage, msg, '⚠️')


def progress_err(stage: str, msg: str):
    progress(stage, msg, '❌')


# ══════════════════════════════════════════════════════
# 桥客户端
# ══════════════════════════════════════════════════════

# 从stages/tdxclaw_client.py复用
# 但为了避免import路径问题，直接内联简单版本

class BridgeClient:
    """
    简化的TdxClaw桥HTTP客户端。

    所有Stage统一使用此客户端，消除重复的requests调用。
    单进程串行，不发并行请求（符合桥的并发限制）。
    """

    def __init__(self, base_url: str = '', timeout: int = 0):
        self.base_url = base_url or CFG.bridge_url
        self.timeout = timeout or CFG.bridge_timeout
        self._session = None

    @property
    def session(self):
        if self._session is None:
            import requests as _req
            self._session = _req.Session()
        return self._session

    def _get(self, endpoint: str) -> Optional[dict]:
        try:
            r = self.session.get(
                f'{self.base_url}/{endpoint}',
                timeout=self.timeout,
            )
            return r.json() if r.status_code == 200 else None
        except Exception as e:
            progress_warn('桥', f'{endpoint} GET失败: {e}')
            return None

    def _post(self, endpoint: str, data: dict) -> Optional[dict]:
        try:
            r = self.session.post(
                f'{self.base_url}/{endpoint}',
                json=data,
                timeout=self.timeout,
            )
            return r.json() if r.status_code == 200 else None
        except Exception as e:
            progress_warn('桥', f'{endpoint} POST失败: {e}')
            return None

    def ping(self) -> bool:
        result = self._get('ping')
        return result is not None

    def quotes(self, codes: List[str]) -> Dict[str, Any]:
        result = self._post('quotes', {'codes': codes})
        return result or {}

    def get_limit_data(self) -> Dict[str, Any]:
        result = self._get('limit_data')
        return result or {}

    def get_sector_data(self) -> Dict[str, Any]:
        result = self._get('sector_data')
        return result or {}

    def get_consecutive_data(self) -> Dict[str, Any]:
        result = self._get('consecutive_data')
        return result or {}

    def get_external_data(self, codes: List[str]) -> Dict[str, Any]:
        result = self._post('external_data', {'codes': codes})
        return result or {}

    def get_wxd_all(self) -> List[Dict[str, Any]]:
        result = self._get('wxd_a_all')
        if isinstance(result, list):
            return result
        return []

    def get_market_data(self) -> Dict[str, Any]:
        result = self._get('market_data')
        return result or {}
