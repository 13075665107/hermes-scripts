---
name: data-refresh
description: 数据刷新技能。用户提到"刷新数据""同步数据""更新行情"时使用。
context: fork
---

# 数据刷新技能 (Data Refresh)

## 使用方法
当用户提到以下关键词时自动触发：
- 刷新数据、同步数据、更新行情
- 数据落后了、拉一下数据
- 更新美股、同步K线

## 核心规则

### 数据新鲜度检查（强制第一步）
```bash
# 检查SQLite中最新的交易日期
sqlite3 /mnt/e/CodeBuddywork/hv5/data/stocks.db "SELECT MAX(trade_date) FROM stocks;"
```
- 落后0天：数据新鲜，可继续
- 落后1天：提示用户，询问是否刷新
- 落后>1天：强制拒绝选股，先刷新数据

### stocks表同步
```bash
python3 /mnt/e/CodeBuddywork/scripts/populate_baostock.py
```
- 用baostock免费API拉全市场股票名称和基本信息
- 约30秒完成，不消耗付费额度

### TDX K线同步
```bash
python3 /mnt/e/wsl-data/hermes/scripts/tdx_sync_wsl.py
```
- 同步通达信K线数据到本地SQLite
- 盘中同步的是上一交易日数据，盘后才是当日数据

### 美股隔夜数据
```bash
python3 /mnt/e/CodeBuddywork/scripts/us_overnight.py
```
- 获取隔夜美股行情（影响A股开盘情绪）
- 建议盘前9:00前执行

### 桥连通检查
```bash
python3 /mnt/e/wsl-data/hermes/local/bin/tdx_bridge.py ping
```
- 验证TdxClaw桥是否正常运行
- 返回pong表示正常，否则需排查

## 典型执行流程
```
步骤1: 桥连通检查 → ping
步骤2: stocks表同步 → populate_baostock.py
步骤3: TDX K线同步 → tdx_sync_wsl.py
步骤4: 美股隔夜(可选) → us_overnight.py
步骤5: 数据新鲜度检查 → SQLite MAX(trade_date)
```

## 禁止事项
- 禁止数据落后超过1天时运行选股
- 禁止跳过数据新鲜度检查直接选股
- 盘中选股需明确告知用户：SQLite没有当天K线，结果基于上一交易日数据

## 常见错误 (Gotchas)

- ❌ 刷新名称时没有先检查 stocks 表是否存在 → 必须先 ensure table
- ❌ 美股隔夜在开盘前没跑 → 开盘前必须 python3 scripts/us_overnight.py
- ❌ 数据新鲜度检查只在 Pipeline 里做 → 手动刷新数据后也要检查 MAX(trade_date)
- ❌ 桥连通检查失败不报 → 桥不通=整个系统断，必须立即标明
- ❌ 刷新过程并行调用桥 → 桥是单进程，同步刷新时必须串行
