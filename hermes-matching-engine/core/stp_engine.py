"""STP engine: straight-through processing from signal to executed order."""
from datetime import datetime
from typing import Dict, Optional

from .types import Order, Trade, OrderSide, OrderType, OrderStatus
from .sequence_engine import SequenceEngine


class StpEngine:
    """Automates signal→validate→execute pipeline with minimal latency."""

    def __init__(self, seq: SequenceEngine):
        self._seq = seq

    def process_signal(self, signal_dict: dict) -> Optional[Order]:
        """Validate then execute a trading signal dict, returning the created Order."""
        errors = self.validate_signal(signal_dict)
        if errors:
            return None
        order = Order(
            order_id=self._seq.next_order_id(),
            code=signal_dict["code"],
            side=OrderSide(signal_dict["side"]),
            order_type=OrderType(signal_dict.get("order_type", "limit")),
            price=signal_dict.get("price", 0.0),
            quantity=signal_dict["quantity"],
            timestamp=datetime.now(),
            stop_price=signal_dict.get("stop_price"),
        )
        return self.execute_order(order)

    def validate_signal(self, signal: dict) -> list[str]:
        errors = []
        if "code" not in signal or not signal["code"]:
            errors.append("missing code")
        if "side" not in signal or signal["side"] not in ("buy", "sell"):
            errors.append("invalid side")
        qty = signal.get("quantity", 0)
        if not isinstance(qty, int) or qty <= 0 or qty % 100 != 0:
            errors.append("quantity must be positive multiple of 100")
        return errors

    def execute_order(self, order: Order) -> Order:
        """Mark order as pending — actual matching handled by MatchingEngine."""
        order.status = OrderStatus.PENDING
        return order
