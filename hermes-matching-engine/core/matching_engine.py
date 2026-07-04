"""撮合引擎 — 价格优先+时间优先"""
from typing import List, Optional
from .types import Order, Trade, OrderSide, OrderStatus
from .order_book import OrderBook


class MatchingEngine:
    """多股票撮合引擎"""
    
    def __init__(self):
        self.books: dict[str, OrderBook] = {}
    
    def _get_book(self, code: str) -> OrderBook:
        if code not in self.books:
            self.books[code] = OrderBook(code)
        return self.books[code]
    
    def add_order(self, order: Order) -> List[Trade]:
        """提交订单并尝试撮合"""
        book = self._get_book(order.code)
        book.add_order(order)
        return self._match(book)
    
    def _match(self, book: OrderBook) -> List[Trade]:
        """限价单撮合: 买价 ≥ 卖价 则成交"""
        trades = []
        
        while True:
            bid = book.get_best_bid()
            ask = book.get_best_ask()
            
            if bid is None or ask is None or bid < ask:
                break
            
            # 撮合: 取最早订单
            buy_level = book.bids[bid]
            sell_level = book.sells[ask]
            
            buy_order = buy_level.orders[0]
            sell_order = sell_level.orders[0]
            
            qty = min(buy_order.remaining, sell_order.remaining)
            price = (bid + ask) / 2  # 撮合价取中间价
            
            # 生成成交
            trade = Trade(
                trade_id=f"T_{len(trades)+1}",
                buy_order_id=buy_order.order_id,
                sell_order_id=sell_order.order_id,
                code=book.code,
                price=price,
                quantity=qty
            )
            trades.append(trade)
            
            # 更新订单状态
            buy_order.filled_qty += qty
            buy_order.filled_price = price
            sell_order.filled_qty += qty
            sell_order.filled_price = price
            
            if buy_order.remaining == 0:
                buy_order.status = OrderStatus.FILLED
                buy_level.remove_order(buy_order.order_id)
                if buy_level.total_quantity == 0:
                    del book.bids[bid]
            else:
                buy_order.status = OrderStatus.PARTIAL
            
            if sell_order.remaining == 0:
                sell_order.status = OrderStatus.FILLED
                sell_level.remove_order(sell_order.order_id)
                if sell_level.total_quantity == 0:
                    del book.sells[ask]
            else:
                sell_order.status = OrderStatus.PARTIAL
        
        return trades
    
    def cancel_order(self, code: str, order_id: str) -> Optional[Order]:
        book = self.books.get(code)
        if book:
            return book.cancel_order(order_id)
        return None
