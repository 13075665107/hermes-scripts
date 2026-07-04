"""事件总线 — 发布/订阅模式，解耦引擎各模块"""
from typing import Callable, Dict, List, Any
from enum import Enum, auto


class EventType(Enum):
    ORDER_NEW = auto()       # 新订单
    ORDER_FILLED = auto()    # 订单成交
    ORDER_CANCELLED = auto() # 订单撤销
    ORDER_REJECTED = auto()  # 订单拒绝
    TRADE = auto()           # 成交
    POSITION_CHANGE = auto() # 持仓变化
    RISK_BREACH = auto()     # 风控触发
    STOP_TRIGGERED = auto()  # 止损触发


class EventBus:
    """轻量级事件总线"""
    
    def __init__(self):
        self._handlers: Dict[EventType, List[Callable]] = {}
    
    def subscribe(self, event_type: EventType, handler: Callable):
        """订阅事件"""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)
    
    def unsubscribe(self, event_type: EventType, handler: Callable):
        """退订事件"""
        if event_type in self._handlers:
            self._handlers[event_type].remove(handler)
    
    def publish(self, event_type: EventType, data: Any = None):
        """发布事件"""
        handlers = self._handlers.get(event_type, [])
        for handler in handlers:
            try:
                handler(data)
            except Exception as e:
                print(f"[EventBus] handler error ({event_type.name}): {e}")
