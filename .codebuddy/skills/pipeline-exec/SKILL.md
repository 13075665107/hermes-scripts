---
name: pipeline-exec
description: Pipeline执行技能。用户提到"跑Pipeline""执行选股""生成报告"时使用。
context: fork
---

# Pipeline执行技能 (Pipeline Exec)

## 使用方法
当用户提到以下关键词时自动触发：
- 跑Pipeline、执行选股、生成报告
- 跑一遍流程、全流程选股
- 出报告

## 核心规则

### 入口命令
```bash
python3 /mnt/e/CodeBuddywork/hv5/pipeline.py
```

### Stage 完整列表（14步）
| 序号 | Stage | 说明 |
|------|-------|------|
| 1 | tool_check | 工具连通性检查（桥/neodata/iWenCai） |
| 2 | data_refresh | 数据刷新（stocks表+TDX K线+美股） |
| 3 | macro | 宏观环境判断（大盘/情绪/资金面） |
| 4 | sentiment | 市场情绪分析 |
| 5 | limit_up | 涨停板分析 |
| 6 | external_picks | 外部选股信号采集 |
| 7 | sector | 板块分析（热点/资金流向） |
| 8 | scoring | 量化评分（GS L1/L2） |
| 9 | screener | 条件筛选 |
| 10 | catalyst | 催化剂分析 |
| 11 | cross_verify | 三源交叉验证 |
| 12 | dark_pool | 暗盘资金拆解（iWenCai） |
| 13 | knowledge | 知识库匹配（历史表现/战法） |
| 14 | report | 生成选股报告 |

### 报告输出路径
```
/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告/选股报告_{YYYYMMDD}_CodeBuddy_CLI.md
```

### 执行后强制校验
```bash
python3 /mnt/e/CodeBuddywork/scripts/validate_report.py
```
校验不通过必须定位问题、修复、重跑。

### 禁止盘中运行
- SQLite没有当天K线数据（盘后才同步）
- 盘中运行 = 用旧数据出报告 = 不可接受
- 如需盘中选股：用桥实时数据+iWenCai+妙想三源交叉，不走Pipeline

## 执行流程
```
1. 检查是否盘中（9:30-15:00）→ 是则拒绝Pipeline，改用实时三源
2. 数据新鲜度检查 → 落后>1天先刷新
3. 运行 pipeline.py → 监控14个Stage进度
4. 运行 validate_report.py → 校验通过才算完成
5. 报告存Obsidian → 通知用户
```

## 异常处理
- Stage失败：查看日志，修复后从失败Stage继续
- 桥不通：跳过含桥的Stage，标注数据缺失
- 校验不通过：输出不通过项，人工判断是否强制出报告

## 常见错误 (Gotchas)

- ❌ 直接用 python3 hv5/pipeline.py 而不清除缓存 → 必须确保缓存已自动清除
- ❌ 盘中(14:30前)跑 Pipeline → SQLite 当天 K线未入库，数据全是旧的
- ❌ Pipeline 失败后不清除 artifacts 就重跑 → 失败状态残留在缓存中
- ❌ --resume 恢复时不知道之前卡在哪个 Stage → 先用 --state 查看
- ❌ 跑完不验证报告 → 必须 python3 scripts/validate_report.py 检查
- ❌ gs_scorer 返回空也不报 → scoring Stage 必须有有效数据才继续
