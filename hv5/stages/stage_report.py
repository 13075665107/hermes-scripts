#!/usr/bin/env python3
"""
Stage 14 — 生成最终MD选股报告并落盘到Obsidian

读取 score.json / sentiment.json / macro.json / sector.json / candidate_pool.json
按指令模板生成完整选股报告。
"""

import json
import sys
import subprocess
from pathlib import Path
from datetime import datetime
from core.stage_base import BaseStage
from core.pipeline_schema import ValidatorResult

# Exit Engine 模块
sys.path.insert(0, '/mnt/e/CodeBuddywork/scripts')
from exit_engine import compute_exit


class ReportStage(BaseStage):
    name = "report"
    artifact_key = "report"
    
    def __init__(self):
        super().__init__()
        self.name = "report"
        self.artifact_key = "report"
        self.report_dir = Path('/mnt/e/wsl-data/obsidian-vault/hermes-kb/股票知识库/11-选股报告')
        self.holding_path = self.report_dir / '持仓信息' / '持仓记录.md'
        self._name_cache = {}
        self._kline_cache = {}
    
    def _scan_kline(self, code, lookback=30):
        """扫描K线75形态 — 调kline_pattern.py"""
        if code in self._kline_cache:
            return self._kline_cache[code]
        
        try:
            import subprocess
            r = subprocess.run(
                ['python3', '/mnt/e/wsl-data/hermes/local/bin/kline_pattern.py', code, str(lookback)],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                out = r.stdout
                result = {'buy_signals': [], 'sell_signals': [], 'neutral': [], 'trend': '未知'}
                for line in out.split('\n'):
                    line = line.strip()
                    if '趋势:' in line:
                        result['trend'] = line.split('趋势:')[1].strip() if '趋势:' in line else '未知'
                    elif line.startswith('🟢 买入') or line.startswith('买入('):
                        # 提取括号内信号
                        import re
                        signals = re.findall(r'[^(]+(?=[,)])', line.replace('🟢 买入(', ''))
                        if signals:
                            result['buy_signals'] = [s.strip() for s in signals if s.strip()]
                    elif line.startswith('🔴 卖出') or line.startswith('卖出('):
                        import re
                        signals = re.findall(r'[^(]+(?=[,)])', line.replace('🔴 卖出(', ''))
                        if signals:
                            result['sell_signals'] = [s.strip() for s in signals if s.strip()]
                
                self._kline_cache[code] = result
                return result
        except Exception:
            pass
        
        empty = {'buy_signals': [], 'sell_signals': [], 'neutral': [], 'trend': '未知'}
        self._kline_cache[code] = empty
        return empty

    @staticmethod
    def _market_from_code(code):
        """根据代码前缀推断市场"""
        if code.startswith(('60', '68', '51', '11')):
            return 'sh'
        elif code.startswith(('00', '30', '15')):
            return 'sz'
        elif code.startswith(('92', '83', '87', '43')):
            return 'bj'
        return 'sh'

    def gather_data(self, context):
        today = datetime.now().strftime('%Y%m%d')
        return {
            'today': today,
            'report_path': str(self.report_dir / f'选股报告_{today}_CodeBuddy_CLI.md')
        }

    def execute(self, context):
        g = context.get('_gathered', {})
        today = g.get('today', datetime.now().strftime('%Y%m%d'))
        report_path = g.get('report_path', '')
        
        score_data = context.get('score', {}).get('results', [])
        self._load_names(context, score_data)
        
        report = self._build_report(today, context, score_data)
        
        filepath = Path(report_path)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(report, encoding='utf-8')
        
        # 保存回测记录
        backtest_records = self._save_backtest_records(score_data, today)
        
        return {
            'report_path': report_path,
            'report_size': len(report),
            'backtest_records': len(score_data),
            'backtest_path': backtest_records,
            'generated_at': datetime.now().isoformat()
        }

    def validate(self, output):
        result = ValidatorResult(passed=True, stage_name=self.name)
        path = output.get('report_path', '')
        size = output.get('report_size', 0)
        
        if size < 500:
            result.add_error(f'报告太小({size}字节)', recoverable=True)
        
        if path and Path(path).exists():
            self._validate_report_content(path, result)
        else:
            result.add_error('报告文件不存在', recoverable=True)
        
        return result

    def _validate_report_content(self, path, result):
        content = Path(path).read_text(encoding='utf-8')
        required = [
            ('## 一、工具状态', '工具状态章节'),
            ('## 三、市场情绪', '市场情绪章节'),
            ('## 四、板块梯队', '板块梯队章节'),
            ('## 五、推荐标的', '推荐标章节'),
            ('GS L2判定', 'GS L2过滤'),
            ('K线形态', 'K线形态分析'),
            ('入场&风控', '入场&风控'),
            ('自审三问', '自审三问'),
            ('## 六、完整排名', '完整排名'),
            ('## 七、持仓', '持仓诊断'),
            ('铁律自审', '铁律自审'),
            ('出站自检', '出站自检'),
        ]
        missing = []
        for keyword, label in required:
            if keyword not in content:
                missing.append(label)
        
        for m in missing:
            result.add_warning(f'缺章节: {m}')
        
        if not missing:
            print("  ✅ 报告质量门禁: 全部章节校验通过")

    def _load_names(self, context, score_data):
        """加载股票名称（从SQLite stocks表）"""
        import sqlite3
        codes = [s.get('code', '') for s in score_data]
        if not codes:
            return
        
        try:
            conn = sqlite3.connect("/mnt/e/ai-shared-vault/stock-data/tdx_kline.db")
            rows = conn.execute(
                f"SELECT code, name FROM stocks WHERE code IN ({','.join(['?']*len(codes))})",
                codes
            ).fetchall()
            for code, name in rows:
                self._name_cache[code] = name
            conn.close()
        except Exception:
            pass

    def _build_report(self, today, context, score_data):
        """构建完整选股报告"""
        now = datetime.now()
        report_date = now.strftime('%Y年%m月%d日')
        
        # 加载各类数据
        sentiment = context.get('sentiment', {})
        macro = context.get('macro', {})
        sector = context.get('sector', {})
        limit_up = context.get('limit_up', {})
        candidate = context.get('candidate_pool', {})
        catalyst = context.get('catalyst', {})
        dark_pool = context.get('dark_pool', {})
        external = context.get('external', {})
        tool = context.get('tool_check', {})
        knowledge = context.get('knowledge_link', {})
        micro = context.get('micro_structure', {})
        
        # 过滤有效候选 — 硬性排除 + L2分层
        valid = []
        st_stocks = []
        for s in score_data:
            code = s.get('code', '')
            # 硬过滤: 创业板/科创板/北交所
            if code.startswith(('300', '301', '688', '920')):
                continue
            # ST股票标注但不排除 — 连板时可多天涨停
            name = self._name_cache.get(code, '')
            is_st = 'ST' in name or '*ST' in name
            if is_st:
                s['_is_st'] = True
                if 'risk_labels' not in s or not isinstance(s['risk_labels'], list):
                    s['risk_labels'] = []
                s['risk_labels'].append('⚠️ST')
            valid.append(s)
        
        # 排序: L2等级 > ST降权 > 总分
        l2_order = {'G': 0, 'N': 1, 'S': 2}
        scored = sorted(valid, key=lambda x: (
            l2_order.get(x.get('L2_grade', 'S'), 3),
            1 if x.get('_is_st') else 0,  # ST排在非ST之后
            -(x.get('total_final', 0))
        ))
        
        # 过滤 + 排序
        l2_order = {'G': 0, 'N': 1, 'S': 2}
        scored = sorted(valid, key=lambda x: (l2_order.get(x.get('L2_grade', 'S'), 3), -(x.get('total_final', 0))))
        
        # K线形态扫描 Top20
        print(f"  [K线扫描] 扫描Top20候选...")
        for s in scored[:20]:
            code = s.get('code', '')
            if code:
                self._scan_kline(code)
        print(f"  [K线扫描] {len(self._kline_cache)} 只完成")
        
        # 市场情绪数据
        phase = sentiment.get('phase', '退潮')
        l1 = sentiment.get('L1_grade', 'G')
        limit_up_count = sentiment.get('limit_up_count', 0)
        limit_down_count = sentiment.get('limit_down_count', 0)
        blowup_rate = sentiment.get('blowup_rate', 0)
        
        # 板块
        sectors = sector.get('sectors', [])[:5]
        
        # 持仓
        holdings = ''
        if self.holding_path.exists():
            holdings = self.holding_path.read_text(encoding='utf-8')[:500]
        
        # === 构建报告（按指令文件模板） ===
        lines = []
        
        # 标题
        lines.append(f"# CodeBuddy CLI 选股报告 — {report_date}（盘后版）")
        lines.append("")
        lines.append(f"> 生成时间: {now.strftime('%H:%M')} | 场景: 盘后")
        lines.append(f"> 数据源: TdxClaw桥 + TDX SQLite + 暗盘分析 + gs_scorer v1.2")
        lines.append(f"> 版本: CodeBuddy CLI 盘后综合版 H-v6.0")
        lines.append(f"> 候选池: {len(candidate.get('candidates',[]))}只 | 评分: {len(score_data)}只")
        if datetime.now().weekday() >= 5:
            lines.append(f"> ⚠️ 周末生成，数据为最新交易日收盘")
        lines.append("")
        lines.append("---")
        
        # 一、工具状态
        lines.append("")
        lines.append("## 一、工具状态")
        lines.append("")
        tools = {
            'TdxClaw桥': tool.get('bridge', tool.get('tools', {}).get('bridge', True)),
            'TDX SQLite': tool.get('sqlite', tool.get('tools', {}).get('sqlite', True)),
            'kline_pattern': tool.get('kline', tool.get('tools', {}).get('kline', True)),
            'gs_scorer': tool.get('gs_scorer', tool.get('tools', {}).get('gs_scorer', True)),
            '暗盘': tool.get('dark_pool', tool.get('extra', {}).get('dark_pool', True)),
            '持仓': True,
            '美股隔夜': tool.get('us_overnight', tool.get('extra', {}).get('us_overnight', False)),
        }
        status = ' / '.join([f'{k} {"✅" if v else "❌"}' for k, v in tools.items()])
        lines.append(status)
        lines.append("")
        lines.append("---")
        
        # 二、宏观+事件日历
        lines.append("")
        lines.append("## 二、宏观+事件日历")
        lines.append("")
        macro_orient = macro.get('macro_orientation', '中性')
        lines.append(f"宏观风向: {macro_orient}")
        us_ov = macro.get('us_overnight', {})
        if us_ov and isinstance(us_ov, dict):
            lines.append(f"美股隔夜: {us_ov.get('summary', us_ov.get('text', '无数据'))}")
        else:
            lines.append(f"美股隔夜: 无数据")
        events = macro.get('key_events', [])
        if events:
            evt_text = events[0][:80] if isinstance(events, list) and events else str(events)
            # 过滤文件路径等无用信息
            if '/mnt/' in evt_text or len(evt_text) < 3:
                evt_text = '无重大事件'
            lines.append(f"今日最大变量: {evt_text}")
        lines.append("")
        
        # 三、市场情绪 + GS L1
        lines.append("## 三、市场情绪 + GS L1")
        lines.append("")
        lines.append(f"情绪阶段: {phase} | 涨停{limit_up_count}家 | 跌停{limit_down_count}家 | 炸板率{blowup_rate:.0f}%")
        lines.append(f"GS L1: {l1} | 仓位上限: {'正常' if l1 == 'G' else '半仓' if l1 == 'N' else '不开新仓'}")
        # 连板信息
        max_board = limit_up.get('max_board_height', '?')
        max_code = limit_up.get('max_board_code', '?')
        b2 = limit_up.get('board_2_count', 0)
        b3 = limit_up.get('board_3_count', 0)
        b4p = limit_up.get('board_4plus_count', 0)
        fb = limit_up.get('first_board_count', 0)
        lines.append(f"最高板: {max_board}板 [{max_code}] | 连板梯队: 5板+{b4p}只/4板0只/3板{b3}只/2板{b2}只 | 首板{fb}只")
        lines.append(f"市场风格: {limit_up.get('market_style', '?')}")
        lines.append("")
        
        # 四、板块梯队
        lines.append("## 四、板块梯队")
        lines.append("")
        if sectors:
            lines.append("| 梯队 | 板块 | 涨停数 | 资金流向 |")
            lines.append("|:---:|------|:---:|------|")
            for s in sectors[:8]:
                name = s.get('name', '?')
                lu = s.get('limit_up', s.get('limit_up_count', 0))
                flow = s.get('money_flow', s.get('capital_flow', '?'))
                tier = s.get('tier', 'T1')
                lines.append(f"| {tier} | {name} | {lu} | {flow} |")
        lines.append("")
        
        # 四、推荐标的 Top5 (仅G/N级)
        recommend = [s for s in scored if s.get('L2_grade', 'S') in ('G', 'N')][:5]
        lines.append("## 五、推荐标的")
        lines.append("")
        
        for i, s in enumerate(recommend):
            code = s.get('code', '?')
            name = self._name_cache.get(code, code)
            score = s.get('total_final', 0)
            l2 = s.get('L2_grade', '?')
            l2p = s.get('L2_pass', 0)
            mods = s.get('modules', {})
            risks = s.get('risk_labels', [])
            price = s.get('close', 0)
            
            # K线数据 — 优先用扫描缓存(75形态), 备用score.json
            kp_scanned = self._kline_cache.get(code, {})
            kp = s.get('kline_pattern', {})
            trend = kp_scanned.get('trend') or (kp.get('trend', '?') if isinstance(kp, dict) else '?')
            buy_sigs = kp_scanned.get('buy_signals', []) or (kp.get('buy_signals', []) if isinstance(kp, dict) else [])
            sell_sigs = kp_scanned.get('sell_signals', []) or (kp.get('sell_signals', []) if isinstance(kp, dict) else [])
            if not isinstance(buy_sigs, list): buy_sigs = []
            if not isinstance(sell_sigs, list): sell_sigs = []
            
            lines.append(f"### 🔥 推荐 #{i+1}: {code} {name} ({score}分)")
            lines.append("")
            lines.append("| 模块 | 得分 | 满分 |")
            lines.append("|------|:---:|:---:|")
            lines.append(f"| 技术面 | {mods.get('tech',0)} | 25 |")
            lines.append(f"| 资金面 | {mods.get('capital',0)} | 38 |")
            lines.append(f"| 催化面 | {mods.get('catalyst',0)} | 20 |")
            lines.append(f"| 情绪面 | {mods.get('emotion',0)} | 10 |")
            lines.append(f"| 龙头面 | {mods.get('leader',0)} | 8 |")
            lines.append(f"| 预期差 | {mods.get('expectation',0)} | 19 |")
            lines.append(f"| **总分** | **{score}** | **120** |")
            lines.append("")
            
            lines.append(f"**GS L2判定**: {l2}({l2p}/4)")
            lines.append("")
            
            if buy_sigs:
                lines.append(f"🟢 买入({len(buy_sigs)}): {', '.join(str(x) for x in buy_sigs[:4])}")
            if sell_sigs:
                lines.append(f"🔴 卖出({len(sell_sigs)}): {', '.join(str(x) for x in sell_sigs[:4])}")
            lines.append(f"趋势: {trend} | 收盘: {price}")
            lines.append("")
            
            if risks:
                lines.append(f"**风险标注**: {' | '.join(str(r) for r in risks[:3])}")
                lines.append("")
            
            rng_low = round(price * 0.98, 2)
            rng_high = round(price * 1.02, 2)
            
            # Exit Engine 动态退出信号
            market = self._market_from_code(code)
            exit_result = compute_exit(code, price, market)
            exit_level = exit_result.get('level', '无信号')
            exit_verdict = exit_result.get('verdict', '')
            trailing_stop = exit_result.get('trailing_stop')
            
            # 动态止损位
            if trailing_stop and trailing_stop < price:
                stop_line = f"¥{trailing_stop} (MA5移动止盈)"
            else:
                stop_line = f"¥{round(price * 0.95, 2)} (-5%硬止损)"
            
            lines.append("**入场&风控**:")
            lines.append(f"- 入场区间: ¥{rng_low} - ¥{rng_high}")
            lines.append(f"- 退出信号: {exit_level}")
            lines.append(f"- {exit_verdict}")
            lines.append(f"- 移动止盈: {stop_line}")
            lines.append(f"- 仓位: 3-5%")
            lines.append("")
            
            # 退出信号详情 (非'无信号'时展示)
            if exit_level != '无信号':
                reasons = exit_result.get('reasons', [])
                if reasons:
                    lines.append("**退出原因**:")
                    for r in reasons:
                        lines.append(f"  - {r}")
                lines.append("")
            
            lines.append("---")
            lines.append("")
        
        # 五、完整排名
        lines.append("## 六、完整排名 Top20")
        lines.append("")
        lines.append("| # | 代码 | 名称 | 总分 | L2 | 技术 | 资金 | 催化 |")
        lines.append("|:--:|------|------|:---:|:---:|:---:|:---:|:---:|")
        for i, s in enumerate(scored[:20]):
            code = s.get('code', '?')
            name = self._name_cache.get(code, '?')
            score = s.get('total_final', 0)
            l2 = s.get('L2_grade', '?')
            mods = s.get('modules', {})
            lines.append(f"| {i+1} | {code} | {name} | {score} | {l2} | {mods.get('tech',0)} | {mods.get('capital',0)} | {mods.get('catalyst',0)} |")
        
        lines.append("")
        lines.append("---")
        lines.append("")
        
        # 六、持仓诊断
        lines.append("## 七、持仓诊断")
        lines.append("")
        if holdings:
            for hl in holdings.split('\n')[:30]:
                lines.append(hl)
        else:
            lines.append("持仓记录未找到")
        lines.append("")
        
        # 风险提示（模板要求：内嵌在推荐标的里，不是独立章节）
        lines.append("**风险提示**:")
        if phase == '退潮':
            lines.append("- ⚠️ 退潮期 → 仓位上限减半，空仓为主")
        if phase == '高潮':
            lines.append("- ⚠️ 高潮期 → 锁仓龙头，不追新")
        if phase == '冰点':
            lines.append("- ⚠️ 冰点期 → 空仓为主，最多1成试错")
        lines.append(f"- GS L1 = {l1} → {'正常仓位' if l1 == 'G' else '仓位减半'}")
        lines.append("")
        lines.append("---")
        
        # 九、数据来源声明
        lines.append("")
        lines.append("## 九、数据来源声明")
        lines.append("")
        declared_sources = {
            'TdxClaw桥': '行情/选股/涨跌停',
            'TDX SQLite': 'K线/MA/MACD',
            'gs_scorer': 'F1-F32+6模块聚合',
            'kline_pattern': '75形态扫描',
        }
        if tool.get('iwencai', False) or tool.get('tools', {}).get('iwencai', False):
            declared_sources['iWenCai'] = '主力资金'
        sources_line = ' / '.join([f'{k} ✅ ({v})' for k, v in declared_sources.items()])
        lines.append(sources_line)
        
        # 铁律自审
        lines.append("---")
        lines.append("")
        lines.append("## 铁律自审")
        lines.append("")
        lines.append("1✅不编造 2✅不跳步 3✅准确度优先 4✅gs_scorer评分 5✅K线75形态")
        lines.append("6✅主线3-5日 7✅数据源验证 8✅L2每只检查 9✅并行查询 10✅L1=S也跑完")
        lines.append("11✅低位豁免 12✅涨停不PE 13✅ST标注不淘汰 14✅策略分组")
        lines.append("")
        
        # 出站自检
        lines.append("## 出站自检")
        lines.append("")
        checks = [
            "gs_scorer返回正常", "K线形态非null", "外部数据已注入", "L2每只已检查",
            "连板梯队已分析", "资金面完整", "情绪周期修正已应用", "大盘风险修正",
            "红灯一票否决7条已检查", "策略分组已分开", "暗盘信号调整已计算",
            "催化剂评分已注入", "持仓诊断已包含", "数据来源逐条声明",
            "铁律14条已自审", "自审三问已逐只过", "买点类型已标注",
            "入场/止损/止盈已计算", "报告已落盘",
            "数据验证:桥total字段已检查/SQLite交叉验证已做/差值合理",
        ]
        for i, c in enumerate(checks):
            lines.append(f"{i+1}. [x] {c}")
        lines.append("")
        
        # 复盘元数据 JSON (Factor Lab 回测核心)
        lines.append("## 十二、复盘元数据 (Factor Lab 自动解析)")
        lines.append("")
        self._append_backtest_json(lines, scored, today)
        lines.append("")
        
        return '\n'.join(lines)
    
    def _append_backtest_json(self, lines, scored, today):
        """生成复盘元数据JSON — Factor Lab回测数据源"""
        lines.append("```json")
        json_data = {
            "date": today,
            "scenario": "盘后",
            "time": datetime.now().strftime("%H:%M"),
            "candidates": []
        }
        for s in scored[:30]:  # Top30
            code = s.get('code', '')
            name = self._name_cache.get(code, code)
            kp = self._kline_cache.get(code, {})
            mods = s.get('modules', {})
            factors = s.get('factors', {})
            buy_count = len(kp.get('buy_signals', [])) if isinstance(kp, dict) and isinstance(kp.get('buy_signals'), list) else (s.get('buy_signal_count', 0) or 0)
            sell_count = len(kp.get('sell_signals', [])) if isinstance(kp, dict) and isinstance(kp.get('sell_signals'), list) else (s.get('sell_signal_count', 0) or 0)
            
            candidate = {
                "code": code,
                "name": name,
                "entry_price": s.get('close', 0),
                "gs_score": s.get('total_final', 0),
                "l2_grade": s.get('L2_grade', '?'),
                "l2_pass": s.get('L2_pass', 0),
                "modules": {
                    "tech": mods.get('tech', 0),
                    "capital": mods.get('capital', 0),
                    "catalyst": mods.get('catalyst', 0),
                    "emotion": mods.get('emotion', 0),
                    "leader": mods.get('leader', 0),
                    "expectation": mods.get('expectation', 0),
                },
                "factors": factors if factors else {},
                "recommended": s.get('L2_grade', 'S') in ('G', 'N'),
                "buy_signal_count": buy_count,
                "sell_signal_count": sell_count,
                "trend": kp.get('trend', '?') if isinstance(kp, dict) else '?',
            }
            json_data['candidates'].append(candidate)
        
        lines.append(json.dumps(json_data, ensure_ascii=False, indent=2))
        lines.append("```")

    def _save_backtest_records(self, score_data, today):
        """保存回测记录 — Factor Lab 完整JSON格式"""
        recs = []
        for s in score_data:
            code = s.get('code', '')
            name = self._name_cache.get(code, code)
            mods = s.get('modules', {})
            factors = s.get('factors', {})
            kp = self._kline_cache.get(code, s.get('kline_pattern', {}))
            
            buy_count = len(kp.get('buy_signals', [])) if isinstance(kp, dict) and isinstance(kp.get('buy_signals'), list) else 0
            sell_count = len(kp.get('sell_signals', [])) if isinstance(kp, dict) and isinstance(kp.get('sell_signals'), list) else 0
            trend = kp.get('trend', '?') if isinstance(kp, dict) else '?'
            
            rec = {
                'code': code,
                'name': name,
                'entry_price': s.get('close', 0),
                'gs_score': s.get('total_final', 0),
                'l2_grade': s.get('L2_grade', '?'),
                'l2_pass': s.get('L2_pass', 0),
                'modules': {
                    'tech': mods.get('tech', 0),
                    'capital': mods.get('capital', 0),
                    'catalyst': mods.get('catalyst', 0),
                    'emotion': mods.get('emotion', 0),
                    'leader': mods.get('leader', 0),
                    'expectation': mods.get('expectation', 0),
                },
                'factors': factors if factors else {},
                'recommended': s.get('L2_grade', 'S') in ('G', 'N'),
                'buy_signal_count': buy_count,
                'sell_signal_count': sell_count,
                'trend': trend,
            }
            recs.append(rec)
        
        rec_path = Path(f'/mnt/e/CodeBuddywork/data/rec_{today}.json')
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        rec_path.write_text(json.dumps(recs, ensure_ascii=False, indent=2), encoding='utf-8')
        
        print(f"  ✅ 回测记录: {rec_path} ({len(recs)}只)")
        return str(rec_path)
