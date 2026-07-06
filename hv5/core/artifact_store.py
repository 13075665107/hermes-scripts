#!/usr/bin/env python3
"""
H-v5 Engine — 成果仓库 (Artifact Store) v2.0

管理 artifacts/ 目录下的所有JSON文件。
支持：
  - SHA256哈希校验
  - 断点恢复
  - 原子写入（v2.0）
  - Stage状态索引（v2.0）
"""

import json
import hashlib
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, field


@dataclass
class ArtifactMeta:
    """成果元数据"""
    stage_key: str
    size: int = 0
    sha256: str = ''
    created_at: str = ''
    updated_at: str = ''


class ArtifactStore:
    """
    成果仓库。

    管理Stage输出成果的读写、哈希校验和断点恢复。
    每个Stage的成果存储在 artifacts/{stage_key}.json
    索引存储在 artifacts/.index.json
    """

    def __init__(self, artifacts_dir: str):
        self.dir = Path(artifacts_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._index_path = self.dir / '.index.json'
        self._cache: Dict[str, ArtifactMeta] = {}
        self._load_index()

    # ── 读写API ──

    def write(self, stage_key: str, data: dict) -> bool:
        """
        原子写入stage成果。

        使用临时文件+重命名实现原子写入，防止崩溃导致数据损坏。
        """
        try:
            content = json.dumps(data, ensure_ascii=False, indent=2)
            sha = hashlib.sha256(content.encode()).hexdigest()

            tmp = self.dir / f'.{stage_key}.tmp'
            final = self.dir / f'{stage_key}.json'

            tmp.write_text(content, encoding='utf-8')
            tmp.rename(final)

            meta = ArtifactMeta(
                stage_key=stage_key,
                size=len(content),
                sha256=sha,
                created_at=self._cache[stage_key].created_at
                if stage_key in self._cache
                else datetime.now().isoformat(),
                updated_at=datetime.now().isoformat(),
            )
            self._cache[stage_key] = meta
            self._save_index()
            return True
        except (OSError, TypeError) as e:
            print(f'  ⚠️ ArtifactStore 写入失败 {stage_key}: {e}')
            return False

    def read(self, stage_key: str) -> Optional[dict]:
        """读取stage成果，自动验证SHA256"""
        path = self.dir / f'{stage_key}.json'
        if not path.exists():
            return None

        try:
            content = path.read_text(encoding='utf-8')
            data = json.loads(content)

            # SHA256验证
            if stage_key in self._cache:
                expected = self._cache[stage_key].sha256
                actual = hashlib.sha256(content.encode()).hexdigest()
                if expected and actual != expected:
                    print(f'  ⚠️ {stage_key} SHA256 不匹配，可能被外部修改')

            return data
        except (json.JSONDecodeError, OSError):
            return None

    def exists(self, stage_key: str) -> bool:
        """检查stage成果是否存在"""
        if stage_key in self._cache:
            return True
        path = self.dir / f'{stage_key}.json'
        return path.exists()

    def delete(self, stage_key: str) -> bool:
        """删除stage成果"""
        path = self.dir / f'{stage_key}.json'
        if path.exists():
            try:
                path.unlink()
                self._cache.pop(stage_key, None)
                self._save_index()
                return True
            except OSError:
                return False
        return False

    # ── 索引管理 ──

    def list_artifacts(self) -> Dict[str, ArtifactMeta]:
        """列出所有成果"""
        result = {}
        for meta in self._cache.values():
            result[meta.stage_key] = meta

        # 扫描文件系统补全索引
        for f in sorted(self.dir.glob('*.json')):
            key = f.stem
            if key.startswith('.'):
                continue
            if key not in result:
                try:
                    content = f.read_text(encoding='utf-8')
                    result[key] = ArtifactMeta(
                        stage_key=key,
                        size=len(content),
                        sha256=hashlib.sha256(content.encode()).hexdigest(),
                        created_at=datetime.fromtimestamp(
                            f.stat().st_mtime
                        ).isoformat(),
                        updated_at=datetime.now().isoformat(),
                    )
                except OSError:
                    pass

        return result

    def get_completed_stages(self) -> List[str]:
        """获取已完成Stage列表（按注册顺序）"""
        meta_map = self.list_artifacts()
        return [
            k for k in sorted(meta_map.keys())
            if meta_map[k].size > 0
        ]

    def get_next_stage(self, dag: List[tuple]) -> Optional[str]:
        """获取下一个待执行的Stage"""
        completed = set(self.get_completed_stages())
        for stage_key, _stage in dag:
            if stage_key not in completed:
                return stage_key
        return None

    # ── 内部方法 ──

    def _load_index(self):
        """加载索引文件"""
        if self._index_path.exists():
            try:
                data = json.loads(self._index_path.read_text(encoding='utf-8'))
                for key, meta in data.items():
                    self._cache[key] = ArtifactMeta(**meta)
            except (json.JSONDecodeError, TypeError):
                self._cache = {}

    def _save_index(self):
        """保存索引文件"""
        try:
            data = {
                key: {
                    'stage_key': meta.stage_key,
                    'size': meta.size,
                    'sha256': meta.sha256,
                    'created_at': meta.created_at,
                    'updated_at': meta.updated_at,
                }
                for key, meta in self._cache.items()
            }
            tmp = self._index_path.with_suffix('.tmp')
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
            tmp.rename(self._index_path)
        except OSError:
            pass

    def clear_all(self):
        """清除所有成果（用于Pipeline新执行前）"""
        for f in self.dir.glob('*.json'):
            try:
                f.unlink()
            except OSError:
                pass
        self._cache.clear()
        self._save_index()
