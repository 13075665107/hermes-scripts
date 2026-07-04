"""订单簿 — 维护买卖盘口的限价单队列"""
from sortedcontainers import SortedList
from typing import Dict, List, Optional, Tuple
from .types import Order, OrderSide, OrderStatus
from .price_level import PriceLevel


class OrderBook:
    """单只股票的订单簿"""
    
    def __init__(self, code: str):
        self.code = code
        self.bids: Dict[float, PriceLevel] = {}  # 买盘: price → PriceLevel
        self.sells: Dict[float, PriceLevel] = {} # 卖盘: price → PriceLevel
        self._order_index: Dict[str, Order] = {}  # order_id → Order
    
    def add_order(self, order: Order) -> None:
        """添加订单到订单簿"""
        book = self.bids if order.side == OrderSide.BUY else self.sells
        
        if order.price not in book:
            book[order.price] = PriceLevel(order.price, order.side)
        
        book[order.price].add_order(order)
        self._order_index[order.order_id] = order
    
    def cancel_order(self, order_id: str) -> Optional[Order]:
        """撤销订单"""
        order = self._order_index.pop(order_id, None)
        if order is None:
            return None
        
        order.status = OrderStatus.CANCELLED
        book = self.bids if order.side == OrderSide.BUY else self.sells
        level = book.get(order.price)
        if level:
            level.remove_order(order_id)
            if level.total_quantity == 0:
                del book[order.price]
        
        return order
    
    def get_best_bid(self) -> Optional[float]:
        """最优买价"""
        if self.bids:
            return max(self.bids.keys())
        return None
    
    def get_best_ask(self) -> Optional[float]:
        """最优卖价"""
        if self.sells:
            return min(self.sells.keys())
        return None
    
    def get_spread(self) -> Optional[float]:
        """买卖价差"""
        bid = self.get_best_bid()
        ask = self.get_best_ask()
        if bid and ask:
            return ask - bid
        return None
    
    def get_mid_price(self) -> Optional[float]:
        """中间价"""
        bid = self.get_best_bid()
        ask = self.get_best_ask()
        if bid and ask:
            return (bid + ask) / 2
        return None
    
    def get_depth(self, side: OrderSide, levels: int = 5) -> List[Tuple[float, int]]:
        """获取N档行情"""
        book = self.bids if side == OrderSide.BUY else self.sells
        sorted_prices = sorted(book.keys(),
                              reverse=(side == OrderSide.BUY))
        
        result = []
        for price in sorted_prices[:levels]:
            level = book[price]
            result.append((price, level.total_quantity))
        return result
