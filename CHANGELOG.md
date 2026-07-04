# Hermes选股系统 — 变更日志

> 格式：语义化版本 + 日期 + 核心变更
> 对标 CHANGELOG.md 标准格式

---

## [H-v6.0] — 2026-07-03

### 新增
- **Factor Lab 数据驱动引擎** (hv6/) — 16模块/4Phase/13命令
  - Phase1: Collector(数据采集) + Validator(数据校验)
  - Phase2: Bootstrap(引导测试) + ComboFactor(组合因子) + GridSearch(网格搜索) + SingleFactor(单因子)
  - Phase3: DailyRunner(每日回测) + NewFactorTest(新因子测试) + RejectionReport(淘汰报告) + ResonanceFilter(共振过滤) + WeightAdjuster(权重调整)
  - Reports: HTMLExporter(HTML导出)
- **报告校验 v2.0** — validate_report.py 自动检查19项出站自检
- **三源交叉验证** — 尾盘版Step 6.8 桥+iWenCai+妙想三源对比
- **本地名称缓存** — stocks表+baostock 30秒全市场7206只股票名称
- **DataRefreshStage** — Pipeline Step -1 自动刷新 stocks 表
- **美股隔夜模块** — us_overnight.py 新浪API 3指数+22行业ETF
- **MacroStage** — 三源判断(上证K线+妙想+美股隔夜)
- **Pipeline架构文档 v1.0** — Stage注册/数据流/MacroStage/状态转换/流转图
- **交易分析器 v2.0** — trade_analyzer.py 组合信号/市场环境/投资组合指标/累积盈亏+CSV导出
- **iWenCai额度省流** — 4个Stage禁调，智能留dark_pool独享
- **桥并发限制** — 2线程 + 0.1s分批（避免打挂桥）
- **baostock替代桥做名称缓存** — 30秒全量100%覆盖

### 修复
- 六类分类引擎重写 — _classify_stocks 修复，逆势抱团型0→3只，事件驱动型0→6只
- Pipeline六类分类修复 — 串行执行策略
- 报告格式统一 — 三文件模块权重对齐
- 因子映射补全11个 — factor_winrate.py F_NAMES 29个
- 文档不一致12处修复 — 版本号/行数/日期/路径全量同步

### 变更
- 指令文件拆分为3场景 — 盘后(673行)/尾盘(477行)/竞价(415行)
- 数据源全量清理 — iWenCai/妙想→可选增强，共用规则/Hv5引擎删4文件
- 盘后综合版整合 — 吸���共用规则+Hv5引擎+MOC→一个文件

---

## [H-v5.2] — 2026-07-02

### 新增
- Pipeline六类分类修复 — 串行执行策略
- 指令文件拆分为3场景零互引自包含

### 修复
- 盘后综合版(627行)整合共用规则+Hv5引擎+MOC
- 竞价版/尾盘版自包含化 — 内联规则附录+运行时路径
- 六类分类实测通过

---

## [H-v5.1] — 2026-07-01

### 新增
- Pipeline H-v5引擎初始版本
- 15个Stage完整Pipeline
- GS评分引擎集成
- 六类分类体系（趋势跟踪/逆势抱团/事件驱动/资金博弈/超跌反弹/龙头带动）

---

## [H-v3.1] — 2026-06-30

### 新增
- 初始选股指令文件体系
- 基础Pipeline框架
- 报告模板v1.0

---

## 永久丢失说明 (2026-07-04)

git clean -fd 误删后，以下文件无法恢复：
- CHANGELOG.md (已从内存重建)
- hermes-config.yaml
- hv6/cli.py (已重建)
- scripts/us_overnight.py (已重建)
- scripts/populate_baostock.py (已重建)
- lingxi-* 技能目录 (非核心，可后续补充)
- hermes-matching-engine (实验性模块)
- gtht-skill-shared (共享数据)
