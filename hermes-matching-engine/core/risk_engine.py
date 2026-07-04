"""风控引擎 — 仓位/金额/止损限制检查"""
from dataclasses import dataclass
from typing import Optional
from .types import Order, OrderSide, Position
from .event_bus import EventBus, EventType


@dataclass
class RiskLimits:
    max_position_pct: float = 0.25      # 单票最大仓位 25%
    max_daily_loss: float = -5000.0     # 日最大亏损
    max_single_order_pct: float = 0.10  # 单笔最大仓位 10%
    min_order_amount: float = 1000.0    # 最小下单金额
    max_order_amount: float = 50000.0   # 最大下单金额
    total_capital: float = 100000.0     # 总资金


class RiskEngine:
    """风控引擎"""
    
    def __init__(self, limits: RiskLimits, event_bus: EventBus):
        self.limits = limits
        self.event_bus = event_bus
        self._daily_pnl: float = 0.0
        self._positions: dict = {}  # code → Position
    
    def check_order(self, order: Order) -> tuple[bool, str]:
        """检查订单是否通过风控"""
        # 最小金额
        notional = order.notional
        if notional < self.limits.min_order_amount:
            return False, f"金额不足: {notional:.0f} < {self.limits.min_order_amount:.0f}"
        
        if notional > self.limits.max_order_amount:
            return False, f"金额超限: {notional:.0f} > {self.limits.max_order_amount:.0f}"
        
        # 仓位限制
        if order.side == OrderSide.BUY:
            pos = self._positions.get(order.code)
            current_pct = (pos.market_value / self.limits.total_capital) if pos else 0
            new_pct = current_pct + notional / self.limits.total_capital
            
            if new_pct > self.limits.max_position_pct:
                return False, f"仓位超限: {new_pct:.1%} > {self.limits.max_position_pct:.0%}"
            
            if notional / self.limits.total_capital > self.limits.max_single_order_pct:
                return False, f"单笔超限: {notional / self.limits.total_capital:.1%}"
        
        # 日亏损限制
        if self._daily_pnl < self.limits.max_daily_loss:
            return False, f"日亏损超限: {self._daily_pnl:.0f} < {self.limits.max_daily_loss:.0f}"
        
        return True, "OK"
    
    def update_position(self, position: Position):
        """更新持仓"""
        self._positions[position.code] = position
    
    def record_pnl(self, pnl: float):
        """记录盈亏"""
        self._daily_pnl += pnl
        if self._daily_pnl < self.limits.max_daily_loss:
            self.event_bus.publish(EventType.RISK_BREACH, {
                "type": "daily_loss",
                "pnl": self._daily_pnl,
                "limit": self.limits.max_daily_loss
            })
