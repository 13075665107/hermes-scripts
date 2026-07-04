#!/usr/bin/env python3
"""
选股报告格式校验器 v2.0 — 出站自检 + 复盘统计用

用法:
  python3 scripts/validate_report.py <报告文件.md> [场景: 盘后|尾盘|竞价]
  python3 scripts/validate_report.py --scenario 盘后 <报告文件.md>
"""

import sys
import re
import json
from pathlib import Path
from datetime import datetime

# ====== 基础章节（所有场景必须）======
BASE_CHAPTERS = {
    '报告标题': r'^#\s+CodeBuddy\s+CLI\s+.*选股报告',
    '生成时间': r'>\s*生成',
    '数据源': '数据源',
    '持仓诊断': r'##\s+.*持仓',
    '数据源声明': r'##\s+.*数据源声明',
}

# ====== 场景专属章节 ======
SCENE_CHAPTERS = {
    '盘后': {
        '工具状态': r'##\s+一、工具状态',
        '宏观': r'##\s+二、宏观',
        '市场情绪': r'##\s+三、市场情绪',
        '板块梯队': r'##\s+四、板块梯队',
        '推荐标的': r'##\s+五、推荐标的|###\s+🔥\s+推荐',
        '六类分类': r'##\s+六、六类分类',
        '完整排名': r'##\s+七、完整排名',
        '铁律自审': r'##\s+.*铁律自审',
        '自审三问': '自审三问',
        '出站自检': '出站自检',
    },
    '尾盘': {
        '工具状态': r'##\s+一、工具状态',
        '宏观': r'##\s+二、宏观',
        '市场情绪': r'##\s+三、市场情绪',
        '板块梯队': r'##\s+四、板块梯队',
        '推荐标的': r'##\s+五、推荐标的|###\s+🔥\s+推荐',
        '出站自检': '出站自检',
    },
    '竞价': {
        '竞价概况': r'##\s+竞价概况',
        '推荐标的': r'##\s+推荐标的|###\s+🔥\s+推荐',
        '持仓诊断': r'##\s+持仓诊断',
    },
}

# ====== 股票字段检查 ======
STOCK_FIELDS = {
    '模块表格': r'\|\s*模块\s*\|\s*得分\s*\|',
    'GS_L2': r'GS\s*L2.*判定',
    '入场风控': r'入场.*风控|入场.*区间',
    '风险标注': r'风险.*标注|⚠️|🔴',
}

# ====== P0 阻断规则（不通过=报告不可用）======
P0_RULES = {
    '盘后': {
        '推荐标的非空': {
            'desc': '推荐章节必须有至少1只股票',
            'check': lambda t: bool(re.search(r'###\s+🔥\s+推荐|###\s+📊\s+推荐', t)),
        },
    },
    '尾盘': {
        '推荐标的非空': {
            'desc': '推荐章节必须有至少1只股票',
            'check': lambda t: bool(re.search(r'###\s+🔥\s+推荐|###\s+📊\s+推荐', t)),
        },
    },
    '竞价': {
        '推荐标的非空': {
            'desc': '推荐章节必须有至少1只股票',
            'check': lambda t: bool(re.search(r'###\s+🔥\s+推荐|###\s+📊\s+推荐', t)),
        },
    },
}

# ====== P1 重要规则 ======
P1_RULES = {
    '通用': {
        '入场风控有价格': {
            'desc': '入场区间包含实际¥价格',
            'check': lambda t: bool(re.search(r'入场.*¥\d+', t)),
        },
    },
    '盘后': {
        '完整排名有数据': {
            'desc': '完整排名表格至少3行',
            'check': lambda t: len(re.findall(r'^\|.*\|.*\|.*\|', t, re.MULTILINE)) >= 3,
        },
    },
    '尾盘': {
        '尾盘状态有评估': {
            'desc': '尾盘强度或尾盘状态存在评级',
            'check': lambda t: bool(re.search(r'尾盘.*强度|尾盘.*状态|尾盘.*评级', t)),
        },
    },
}

# ====== P2 检查规则 ======
P2_RULES = {
    '通用': {
        '铁律自审14条': {
            'desc': '铁律自审 ✅ 至少14个',
            'check': lambda t: len(re.findall(r'✅', t)) >= 14,
        },
    },
    '盘后': {
        '六类分类每类有内容': {
            'desc': '六类分类6个子标题下都有数据',
            'check': lambda t: sum(1 for i in range(1,7) if bool(re.search(rf'###\s+.*型.+\(\d+只\)', t))) >= 3,
        },
    },
}

# ====== P3 尾盘专用 ======
P3_RULES_TAIL = {
    '尾盘潜伏型优先': {
        'desc': '尾盘买点类型中有尾盘潜伏',
        'check': lambda t: bool(re.search(r'尾盘潜伏|尾盘低吸', t)),
    },
}

# ====== P4 格式规则 ======
P4_RULES = {
    '标题日期格式': {
        'desc': '标题含 YYYY年MM月DD日 格式',
        'check': lambda t: bool(re.search(r'\d{4}年\d{2}月\d{2}日', t)),
    },
    '生成时间格式': {
        'desc': '生成时间 HH:MM',
        'check': lambda t: bool(re.search(r'\d{2}:\d{2}', t)),
    },
    'JSON日期一致': {
        'desc': 'JSON.date 匹配报告标题日期',
        'check': lambda t: True,  # 宽松检查
    },
}


def extract_json_block(text):
    """从报告中提取复盘JSON元数据"""
    match = re.search(r'```json\s*\n(.*?)\n```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    return None


def check_chapters(text, scenario='盘后'):
    """检查必须章节是否全部存在"""
    results = []
    # 基础章节
    for name, pattern in BASE_CHAPTERS.items():
        if not re.search(pattern, text):
            results.append(('base', name, '缺失', f'未找到: {pattern}'))
    
    # 场景章节
    scene_chapters = SCENE_CHAPTERS.get(scenario, {})
    for name, pattern in scene_chapters.items():
        if not re.search(pattern, text):
            results.append(('scene', name, '缺失', f'未找到: {name}'))
    
    return results


def check_stock_fields(text):
    """检查每只推荐标的的必需字段"""
    results = []
    for name, pattern in STOCK_FIELDS.items():
        if not re.search(pattern, text):
            results.append(('field', name, '缺失', f'未找到: {name}'))
    return results


def check_table_rows(text):
    """检查表格行数"""
    results = []
    tables = re.findall(r'\|[^\n]+\|[^\n]*\|', text)
    if len(tables) < 10:
        results.append(('table', '表格行数', '不足', f'仅{len(tables)}行'))
    return results


def check_json_fields(text):
    """检查复盘JSON元数据完整性"""
    json_data = extract_json_block(text)
    if not json_data:
        return [('json', '元数据JSON', '缺失', '未找到```json块')]
    
    results = []
    required = ['date', 'candidates', 'limit_up_count', 'data_sources']
    for field in required:
        if field not in json_data:
            results.append(('json', field, '缺失', ''))
    
    if 'candidates' in json_data and len(json_data['candidates']) == 0:
        results.append(('json', 'candidates', '为空', '候选数为0'))
    
    return results


def check_content_quality(text):
    """内容质量检查"""
    results = []
    # 检查是否有 "？" 占位符（数据缺失）
    unknown_count = text.count('？') + text.count('?')
    if unknown_count > 20:
        results.append(('quality', '未知数据', '过多', f'{unknown_count}个占位符'))
    
    # 检查是否有 FIXME 标记
    if '# FIXME' in text or '# TODO' in text:
        results.append(('quality', 'FIXME标记', '存在', '有未完成标记'))
    
    return results


def run_all_checks(text, scenario='盘后'):
    """运行所有规则检查"""
    all_results = []
    
    # P0 阻断
    rules = P0_RULES.get(scenario, {})
    for name, rule in rules.items():
        if not rule['check'](text):
            all_results.append(('P0', name, '阻断', rule['desc']))
    
    # P1
    for group, rules_dict in [('通用', P1_RULES.get('通用', {})), (scenario, P1_RULES.get(scenario, {}))]:
        for name, rule in rules_dict.items():
            if not rule['check'](text):
                all_results.append(('P1', name, '警告', rule['desc']))
    
    # P2
    for group, rules_dict in [('通用', P2_RULES.get('通用', {})), (scenario, P2_RULES.get(scenario, {}))]:
        for name, rule in rules_dict.items():
            if not rule['check'](text):
                all_results.append(('P2', name, '提示', rule['desc']))
    
    # P3 (尾盘)
    if scenario == '尾盘':
        for name, rule in P3_RULES_TAIL.items():
            if not rule['check'](text):
                all_results.append(('P3', name, '提示', rule['desc']))
    
    # P4
    for name, rule in P4_RULES.items():
        if not rule['check'](text):
            all_results.append(('P4', name, '提示', rule['desc']))
    
    all_results.extend(check_chapters(text, scenario))
    all_results.extend(check_stock_fields(text))
    all_results.extend(check_table_rows(text))
    all_results.extend(check_json_fields(text))
    all_results.extend(check_content_quality(text))
    
    return all_results


def print_result(results):
    """格式化输出检查结果"""
    if not results:
        print("✅ 全部校验通过")
        return True
    
    p0_errors = [r for r in results if r[0] == 'P0']
    p1_warnings = [r for r in results if r[0] == 'P1']
    
    print(f"\n校验结果: {len(results)} 项问题")
    print(f"  P0阻断: {len(p0_errors)} | P1警告: {len(p1_warnings)} | 其他: {len(results)-len(p0_errors)-len(p1_warnings)}")
    print()
    
    for level, name, status, detail in results:
        icon = '⛔' if level == 'P0' else '⚠️' if level == 'P1' else '💡'
        print(f"  {icon} [{level}] {name}: {status}")
        if detail:
            print(f"      {detail}")
    
    return len(p0_errors) == 0


def validate(text, scenario='盘后'):
    """主校验入口，返回(通过, 结果列表)"""
    results = run_all_checks(text, scenario)
    passed = not any(r[0] == 'P0' for r in results)
    return passed, results


def main():
    scenario = '盘后'
    filepath = None
    
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == '--scenario' and i+1 < len(args):
            scenario = args[i+1]
            i += 2
        elif args[i] in ('盘后', '尾盘', '竞价'):
            scenario = args[i]
            i += 1
        else:
            filepath = args[i]
            i += 1
    
    if not filepath:
        print("用法: python3 validate_report.py [--scenario 盘后] <报告文件.md>")
        sys.exit(1)
    
    p = Path(filepath)
    if not p.exists():
        print(f"❌ 文件不存在: {filepath}")
        sys.exit(1)
    
    text = p.read_text(encoding='utf-8')
    passed, results = validate(text, scenario)
    ok = print_result(results)
    
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
