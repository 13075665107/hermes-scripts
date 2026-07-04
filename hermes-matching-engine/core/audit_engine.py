"""Audit engine: immutable trail of every order/trade/position-change with timestamps."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Dict, List, Optional

from .types import Order, Trade, Position


@dataclass
class AuditEntry:
    timestamp: datetime
    event_type: str  # "order", "trade", "position_change"
    payload: dict = field(default_factory=dict)


class AuditEngine:
    """Records every order, trade, and position change for full auditability."""

    def __init__(self):
        self._log: List[AuditEntry] = []

    def log_order(self, order: Order) -> None:
        self._log.append(AuditEntry(
            timestamp=order.timestamp,
            event_type="order",
            payload={
                "order_id": order.order_id, "code": order.code,
                "side": order.side.value, "price": order.price,
                "quantity": order.quantity, "status": order.status.value,
            }
        ))

    def log_trade(self, trade: Trade) -> None:
        self._log.append(AuditEntry(
            timestamp=trade.timestamp,
            event_type="trade",
            payload={
                "trade_id": trade.trade_id, "code": trade.code,
                "price": trade.price, "quantity": trade.quantity,
                "buy_order": trade.buy_order_id, "sell_order": trade.sell_order_id,
            }
        ))

    def log_position_change(self, code: str, event: dict) -> None:
        self._log.append(AuditEntry(
            timestamp=datetime.now(),
            event_type="position_change",
            payload={"code": code, **event},
        ))

    def get_audit_log(self, start_time: datetime, end_time: datetime) -> List[AuditEntry]:
        return [
            e for e in self._log
            if start_time <= e.timestamp <= end_time
        ]

    def get_daily_summary(self, date: date) -> Dict[str, int]:
        summary: Dict[str, int] = defaultdict(int)
        for e in self._log:
            if e.timestamp.date() == date:
                summary[e.event_type] += 1
        return dict(summary)
