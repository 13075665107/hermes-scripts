---
description: 选股系统核心规则
alwaysApply: true
---

# 选股规则

## 数据源
- 盘中选股：桥实时 > iWenCai > 妙想，三源交叉验证
- 盘后选股：Pipeline (SQLite) + 桥校验
- 个股名称：baostock (30秒全市场)，缓存优先
- 暗盘资金：iWenCai 独享，iWenCai 有额度不浪费在其他查询
- 美股隔夜：us_overnight.py (新浪API)，开盘前必查
- 禁止：东财/eastmoney/AKShare _em函数

## Pipeline 执行
- 入口：python3 hv5/pipeline.py
- 自动清除缓存（保留 tool_check + 当日 knowledge_link）
- 报告带时戳：选股报告_YYYYMMDD_HHMM_CodeBuddy_CLI.md
- 跑完必须校验：python3 scripts/validate_report.py --scenario 盘后 <报告文件>
- 禁止盘中(14:30前)跑 Pipeline

## 桥连接
- TdxClaw 桥是单进程服务，禁止并行调用
- 最大并发 2 线程，间隔 ≥500ms
- 桥不通 = 系统断，必须立即标明

## 报告标准
- 19项出站自检必须全部通过
- 复盘 JSON 元数据必填（Factor Lab 解析用）
- 数据源逐条声明，标注 ✅/❌ 实际状态
- 持仓诊断必须包含操作建议
