#!/usr/bin/env python3
"""
Stage -2.5 — 知识库联动

扫描Obsidian最近3天笔记，提取：
- 市场复盘观点
- 讲师/视频观点
- 当前主线热点
- 风险提示
"""

import os
import re
from pathlib import Path
from datetime import datetime, timedelta
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult


class KnowledgeLinkStage(BaseStage):
    name = "knowledge_link"
    artifact_key = "knowledge_link"

    # 目标扫描目录（只扫有观点的笔记目录）
    SCAN_DIRS = [
        '99-市场复盘',
        '每日快讯',
        '自主学习',
        '04-板块与行业',
        '02-实战策略',
    ]

    # 不扫描的文件模式
    IGNORE_PATTERNS = [
        r'持仓记录',
        r'API密钥',
        r'配置汇总',
        r'系统设定',
        r'指令库',
    ]

    def __init__(self):
        super().__init__()
        self.name = "knowledge_link"
        self.artifact_key = "knowledge_link"
        self.vault = Path(
            '/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库'
        )

    def _should_scan(self, filepath: Path) -> bool:
        """判断是否应扫描此文件"""
        name = filepath.name
        for pat in self.IGNORE_PATTERNS:
            if re.search(pat, name):
                return False
        return True

    def _scan_notes(self, days_back: int = 3) -> list:
        """扫描Obsidian笔记，返回最近N天内的笔记内容"""
        from datetime import timezone

        cutoff = datetime.now() - timedelta(days=days_back)
        cutoff_ts = cutoff.replace(tzinfo=timezone.utc).timestamp()

        notes = []
        for subdir in self.SCAN_DIRS:
            target = self.vault / subdir
            if not target.exists():
                continue
            for f in sorted(target.rglob('*.md')):
                if not self._should_scan(f):
                    continue
                try:
                    mtime = f.stat().st_mtime
                    if mtime < cutoff_ts:
                        continue
                    content = f.read_text(encoding='utf-8', errors='replace')
                    if len(content) < 50:
                        continue
                    notes.append({
                        'path': str(f.relative_to(self.vault)),
                        'dir': subdir,
                        'name': f.stem,
                        'size': len(content),
                        'mtime': datetime.fromtimestamp(mtime).strftime('%m-%d %H:%M'),
                    })
                except OSError:
                    continue

        return notes

    def _extract_themes(self, content: str) -> list:
        """从笔记内容中提取热点主线关键词"""
        themes = []

        # 匹配 #tag 格式
        tags = re.findall(r'#([\u4e00-\u9fffA-Za-z0-9_]{2,20})', content)
        themes.extend(tags)

        # 匹配「主线」相关句子
        for m in re.finditer(r'[主线热点主线].{0,4}[：:]\s*([^\n。；;]{2,40})', content):
            themes.append(m.group(1).strip())

        # 匹配「板块」相关
        for m in re.finditer(r'(?:关注|看好|发酵|轮动到)\s*[：:]?\s*([\u4e00-\u9fff]{2,10}[\u4e00-\u9fff板]?)', content):
            themes.append(m.group(1).strip())

        # 去重 + 截断
        seen = set()
        unique = []
        for t in themes:
            t = t.strip()
            if t and len(t) >= 2 and t not in seen:
                seen.add(t)
                unique.append(t)
        return unique[:15]

    def _extract_risk_warnings(self, content: str) -> list:
        """提取风险提示"""
        warnings = []
        risk_keywords = ['风险', '警惕', '小心', '注意', '避让', '回避', '不追', '减仓', '止损']

        for line in content.split('\n'):
            line = line.strip()
            if not line or line.startswith('#') or line.startswith('>'):
                continue
            # 检查是否包含风险关键词且长度合适
            for kw in risk_keywords:
                if kw in line and 10 <= len(line) <= 120:
                    warnings.append(line)
                    break

        return warnings[:8]

    def _extract_teacher_opinions(self, notes: list) -> list:
        """从复盘/学习笔记中提取讲师观点"""
        opinions = []
        for n in notes:
            if '复盘' in n['dir'] or '学习' in n['dir']:
                # 从文件名推断讲师名字
                name = n['name']
                opinions.append({
                    'source': name,
                    'file': n['path'],
                    'date': n['mtime'],
                })
        return opinions[:5]

    def gather_data(self, context):
        print("  [知识库] 扫描Obsidian最近笔记...")

        # 从 context 获取 tool_check 结果（非必需）
        tool_check = context.get('tool_check', {})
        vault_ok = tool_check.get('tdx_sqlite', True)

        notes = self._scan_notes(days_back=3)
        print(f"  [知识库] 找到 {len(notes)} 条���近笔记")

        return {
            'notes': notes,
            'vault_ok': vault_ok,
        }

    def execute(self, context):
        g = context.get('_gathered', {})
        notes = g.get('notes', [])
        vault_ok = g.get('vault_ok', True)

        # 合并所有笔记内容
        all_content = ''
        for n in notes:
            try:
                fpath = self.vault / n['path']
                all_content += fpath.read_text(encoding='utf-8', errors='replace') + '\n'
            except OSError:
                continue

        # 提取热点主线
        hot_themes = self._extract_themes(all_content)

        # 提取风险提示
        risk_warnings = self._extract_risk_warnings(all_content)

        # 提取讲师观点
        teacher_opinions = self._extract_teacher_opinions(notes)

        # 生成摘要
        lines = []
        if hot_themes:
            lines.append(f"热点主线: {', '.join(hot_themes[:5])}")
        if risk_warnings:
            lines.append(f"风险提示: {len(risk_warnings)}条")
        if teacher_opinions:
            lines.append(f"讲师观点: {len(teacher_opinions)}条")
        lines.append(f"笔记总数: {len(notes)}")
        summary = ' | '.join(lines)

        print(f"  [知识库] 热点: {len(hot_themes)} 风险: {len(risk_warnings)}")
        print(f"  [知识库] 摘要: {summary}")

        return {
            'note_count': len(notes),
            'hot_themes': hot_themes,
            'summary': summary,
            'teacher_opinions': teacher_opinions,
            'risk_warnings': risk_warnings,
            'vault_accessible': vault_ok,
        }

    def validate(self, output):
        """旧API校验 — 笔记扫描结果验证"""
        result = ValidatorResult(passed=True, stage_name=self.name)

        note_count = output.get('note_count', 0)
        hot_themes = output.get('hot_themes', [])

        if note_count == 0:
            result.add_warning('未找到任何笔记（可能非交易日/目录为空）')
        else:
            print(f"  ✅ 知识库: {note_count}条笔记, {len(hot_themes)}个热点")

        if not hot_themes:
            result.add_warning('未提取到明确热点主线')

        return result
