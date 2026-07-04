"""价格层级 — 订单簿中的单个价格档位"""
from dataclasses import dataclass, field
from typing import List, Optional
from .types import Order, OrderSide


@dataclass
class PriceLevel:
    price: float
    side: OrderSide
    orders: List[Order] = field(default_factory=list)

    @property
    def total_quantity(self) -> int:
        return sum(o.remaining for o in self.orders)

    @property
    def order_count(self) -> int:
        return len(self.orders)

    def add_order(self, order: Order):
        self.orders.append(order)

    def remove_order(self, order_id: str) -> Optional[Order]:
        for i, o in enumerate(self.orders):
            if o.order_id == order_id:
                return self.orders.pop(i)
        return None

    def __lt__(self, other):
        if self.side == OrderSide.BUY:
            return self.price > other.price  # 买盘价格高在前
        return self.price < other.price      # 卖盘价格低在前
