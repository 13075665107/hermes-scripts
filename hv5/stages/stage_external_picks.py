#!/usr/bin/env python3
"""
Stage 5.5 — 外部荐股注入 (external_picks.json)

读取 外部荐股候选池.md，提取已验证的股票代码注入候选池。

数据源: Obsidian 11-选股报告/持仓信息/外部荐股候选池.md
功能: 扫描外部荐股的Markdown表格，提取代码(含实际名称列覆盖)
过滤: 仅沪深主板(00/60开头), 排除创业板/科创板/北交所
合并: 与当前候选池合并去重
"""

import re
from pathlib import Path
from datetime import datetime
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult
from core.common import progress_ok, progress_warn


class ExternalPicksStage(BaseStage):
    """外部荐股注入: 五星智投/九方智投推荐合并到候选池"""

    name = 'external_picks'
    artifact_key = 'external_picks'

    def __init__(self):
        super().__init__()
        self.name = 'external_picks'
        self.artifact_key = 'external_picks'
        self.picks_path = Path(
            '/mnt/e/wsl-data/obsidian-vault/hermes-kb'
            '/股票知识库/11-选股报告/持仓信息/外部荐股候选池.md'
        )

    # ── 数据采集 ──

    def gather_data(self, context):
        """读取外部荐股文件"""
        if not self.picks_path.exists():
            progress_warn(self.name, f'外部荐股文件不存在: {self.picks_path}')
            return {'raw_text': '', 'parsed_picks': []}

        raw_text = self.picks_path.read_text(encoding='utf-8')
        parsed = self._parse_picks(raw_text)
        progress_ok(self.name, f'外部荐股文件读取: {len(parsed)}只推荐')
        return {
            'raw_text': raw_text,
            'parsed_picks': parsed,
        }

    # ── 执行 ──

    def execute(self, context):
        """
        解析荐股 → 过滤沪深主板 → 与候选池合并。
        """
        g = context.get('_gathered', {})
        parsed = g.get('parsed_picks', [])

        if not parsed:
            return {
                'picks': [],
                'total': 0,
                'merged_count': 0,
                'updated_at': datetime.now().isoformat(),
            }

        # 过滤: 仅沪深主板
        valid = []
        skipped = []
        for pick in parsed:
            code = pick.get('code', '').strip()
            if not re.match(r'^(00|60)\d{4}$', code):
                skipped.append(pick)
                continue
            valid.append(pick)

        if skipped:
            progress_warn(self.name, f'过滤非主板: {len(skipped)}只')

        # 与当前候选池合并 (去重)
        pool = context.get('candidate_pool', {})
        existing_codes = {
            c.get('code', '') for c in pool.get('candidates', [])
            if isinstance(c, dict)
        }

        merged = []
        merged_count = 0
        for pick in valid:
            code = pick['code']
            names = pick.get('names', [])
            actual_name = names[-1] if names else pick.get('原始名称', '')
            if code in existing_codes:
                # 更新已有候选的名称/来源标记
                merged.append({
                    'code': code,
                    'name': actual_name,
                    'source': 'external_picks',
                    'category': pick.get('category', ''),
                })
            else:
                # 新增到候选池
                merged.append({
                    'code': code,
                    'name': actual_name,
                    'source': 'external_picks',
                    'category': pick.get('category', ''),
                })
                merged_count += 1

        progress_ok(self.name, f'外部荐股合并: 新增{merged_count}只, 共{len(merged)}只')
        return {
            'picks': merged,
            'total': len(merged),
            'merged_count': merged_count,
            'updated_at': datetime.now().isoformat(),
        }

    # ── 提交 ──

    def commit(self, data, store):
        """保存合并结果到 Artifact Store"""
        result = super().commit(data, store)
        merged = data.get('merged_count', 0)
        if merged > 0:
            progress_ok(self.name, f'外部荐股合并结果已落盘: 新增{merged}只')
        return result

    # ── 校验 ──

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        total = output.get('total', 0)
        if total < 1:
            result.add_warning('无外部荐股注入 (继续执行)')
        return result

    # ── 解析 ──

    def _parse_picks(self, raw_text):
        """
        解析Markdown表格格式的外部荐股。

        Markdown表格列:
            | 原始名称 | 代码 | 实际名称 | 类别 |
        或:
            | 原始名称 | 代码 | 类别 |

        提取每行的code, 如果有实际名称列则记录。
        """
        picks = []
        lines = raw_text.split('\n')
        in_table = False
        headers = []

        for line in lines:
            stripped = line.strip()

            # 判断表格开始
            if stripped.startswith('|') and '---' not in stripped:
                if not in_table:
                    # 表头行
                    headers = [h.strip() for h in stripped.strip('|').split('|')]
                    in_table = True
                    continue

                # 数据行
                cells = [c.strip() for c in stripped.strip('|').split('|')]
                if len(cells) < 2:
                    continue

                # 提取代码 (通常在第二列)
                code = ''
                name = ''
                category = ''

                for i, header in enumerate(headers):
                    if i >= len(cells):
                        continue
                    if '代码' in header:
                        code = cells[i]
                    elif '名称' in header and '原始' not in header:
                        name = cells[i]
                    elif '类别' in header:
                        category = cells[i]

                # 如果找不到header映射, 用位置: 代码在第二列
                if not code and len(cells) >= 2:
                    code = cells[1]
                if not name and len(cells) >= 3:
                    name = cells[2]

                # 提取6位数字代码
                code_match = re.search(r'(\d{6})', code)
                if code_match:
                    code = code_match.group(1)
                else:
                    continue

                # 跳过特殊标记行
                if '❌' in category or '查不到' in category:
                    continue

                picks.append({
                    'code': code,
                    '原始名称': cells[0] if cells else '',
                    '实际名称': name,
                    'category': category,
                })

            elif stripped.startswith('> ') and in_table:
                # 脚注行 (如 "> 去重后25只")
                continue
            else:
                in_table = False
                headers = []

        return picks
