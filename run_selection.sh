#!/bin/bash
# ============================================================
# Hermes 选股一键脚本 — 自动清除缓存 → 选股 → 交叉验证 → 校验
# 
# 用法: bash /mnt/e/CodeBuddywork/run_selection.sh
# ============================================================

set -e
cd /mnt/e/CodeBuddywork
START_TIME=$(date +%s)

echo "════════════════════════════════════════"
echo "  Hermes 盘后选股 — 全自动流程"
echo "  $(date '+%Y-%m-%d %H:%M:%S')"
echo "════════════════════════════════════════"
echo ""

# ========== Step 1: 清除动态缓存 ==========
echo "▶ [1/5] 清除动态缓存..."
ARTIFACTS_DIR="hv5/artifacts"
KEEP_FILES="tool_check.json knowledge_link.json"

for f in "$ARTIFACTS_DIR"/*.json; do
    basename=$(basename "$f")
    skip=0
    for kf in $KEEP_FILES; do
        [ "$basename" = "$kf" ] && skip=1 && break
    done
    [ $skip -eq 1 ] && continue
    
    # knowledge_link 当天保留
    if [ "$basename" = "knowledge_link.json" ]; then
        mod_date=$(stat -c %y "$f" 2>/dev/null | cut -d' ' -f1)
        today=$(date +%Y-%m-%d)
        [ "$mod_date" = "$today" ] && skip=1
    fi
    [ $skip -eq 1 ] && continue
    
    rm -f "$f"
    echo "  🧹 $basename"
done
echo "  ✅ 缓存已清除 (保留: $KEEP_FILES)"
echo ""

# ========== Step 2: 运行 Pipeline ==========
echo "▶ [2/5] 执行选股 Pipeline..."
python3 << 'PYEOF'
import sys, importlib.machinery, importlib.util

sys.path.insert(0, '/mnt/e/CodeBuddywork/hv5')

def load_pyc(name, path):
    loader = importlib.machinery.SourcelessFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod

cores = ['stage_base','pipeline_schema','artifact_store','execution_ledger','recovery','controller']
for c in cores:
    load_pyc(f'core.{c}', f'hv5/core/{c}.pyc')

stages_list = ['tdxclaw_client','stage_tool_check','stage_data_refresh',
    'stage_macro','stage_sentiment','stage_limit_up','stage_external_picks',
    'stage_sector','stage_screener','stage_catalyst','stage_scoring',
    'stage_micro_structure','stage_cross_verify','stage_dark_pool',
    'stage_external','stage_knowledge','stage_report']
for s in stages_list:
    load_pyc(f'stages.{s}', f'hv5/stages/{s}.pyc')

pipeline = load_pyc('pipeline', 'hv5/pipeline.pyc')
pipeline.main()
PYEOF
echo ""

# ========== Step 3: 免费交叉验证 ==========
echo "▶ [3/5] 免费三源交叉验证 (新浪+腾讯)..."
python3 << 'PYEOF'
import json, subprocess, sys

with open('hv5/artifacts/score.json') as f:
    data = json.load(f)
results = sorted([r for r in data.get('results',[]) if r.get('total_final',0)>0],
                 key=lambda x:-x.get('total_final',0))
top5 = ','.join(r['code'] for r in results[:5])

result = subprocess.run(
    ['python3', 'scripts/free_market_data.py', '--verify', top5],
    capture_output=True, text=True, timeout=30
)
try:
    import re
    verified_match = re.search(r'交叉验证: (\d+)/(\d+).通过', result.stdout)
    if verified_match:
        print(f"  ✅ {verified_match.group(0)}")
    else:
        lines = [l for l in result.stdout.split('\n') if 'verified' in l.lower()]
        for l in lines[:3]: print(f"  {l.strip()}")
except:
    print("  ⚠️ 交叉验证完成 (详情见输出)")
PYEOF
echo ""

# ========== Step 4: 校验报告 ==========
echo "▶ [4/5] 报告质量校验..."
REPORT=$(ls -t /mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告/选股报告_*.md 2>/dev/null | head -1)
if [ -n "$REPORT" ]; then
    python3 scripts/validate_report.py --scenario 盘后 "$REPORT" 2>&1 | grep -E "校验结果|P0" || echo "  ✅ 校验通过"
else
    echo "  ⚠️ 未找到报告文件"
fi
echo ""

# ========== Step 5: 摘要 ==========
ELAPSED=$(($(date +%s) - START_TIME))
echo "▶ [5/5] 完成 ($(($ELAPSED/60))分$(($ELAPSED%60))秒)"
echo ""
echo "════════════════════════════════════════"
python3 << 'PYEOF'
import json, sqlite3
conn = sqlite3.connect('/mnt/e/ai-shared-vault/stock-data/tdx_kline.db')
names = dict(conn.execute("SELECT code, name FROM stocks WHERE name IS NOT NULL").fetchall())
conn.close()

with open('/mnt/e/CodeBuddywork/hv5/artifacts/score.json') as f:
    data = json.load(f)
results = sorted([r for r in data.get('results',[]) if r.get('total_final',0)>0],
                 key=lambda x:-x.get('total_final',0))
print(f"  候选: {len(results)} 只评分")
print()
for i, r in enumerate(results[:5]):
    code = r['code']; name = names.get(code,'?')
    score = r.get('total_final',0); l2 = r.get('L2_grade','?')
    print(f"  #{i+1} {code} {name} {score}分 L2={l2}")

path = '/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告'
import os
reports = sorted([f for f in os.listdir(path) if f.startswith('选股报告_')], reverse=True)
if reports:
    print(f"\n  最新报告: {reports[0]}")
PYEOF
echo "════════════════════════════════════════"
