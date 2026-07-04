"""核心数据类型定义"""
from enum import Enum, auto
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


class OrderSide(Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(Enum):
    LIMIT = "limit"      # 限价单
    MARKET = "market"    # 市价单
    STOP = "stop"        # 止损单
    STP = "STP"          # 止盈单


class OrderStatus(Enum):
    PENDING = "pending"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


@dataclass
class Order:
    order_id: str
    code: str           # 股票代码
    side: OrderSide
    order_type: OrderType
    price: float        # 限价 (market单为0)
    quantity: int       # 股数 (100的整数倍)
    timestamp: datetime = field(default_factory=datetime.now)
    status: OrderStatus = OrderStatus.PENDING
    filled_qty: int = 0
    filled_price: float = 0.0
    stop_price: Optional[float] = None  # 止损/止盈触发价
    account_id: str = "default"
    metadata: dict = field(default_factory=dict)

    @property
    def remaining(self) -> int:
        return self.quantity - self.filled_qty

    @property
    def notional(self) -> float:
        return self.price * self.quantity


@dataclass
class Trade:
    trade_id: str
    buy_order_id: str
    sell_order_id: str
    code: str
    price: float
    quantity: int
    timestamp: datetime = field(default_factory=datetime.now)
    buy_account: str = "default"
    sell_account: str = "default"


@dataclass 
class Position:
    account_id: str
    code: str
    quantity: int = 0
    avg_cost: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    last_price: float = 0.0
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None

    @property
    def market_value(self) -> float:
        return self.quantity * self.last_price

    @property
    def cost_basis(self) -> float:
        return self.quantity * self.avg_cost
