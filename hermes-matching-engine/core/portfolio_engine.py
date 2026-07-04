"""Portfolio engine: position tracking, PnL calculation, equity aggregation."""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Optional

from .types import Order, Trade, Position, OrderSide


class PortfolioEngine:
    """Tracks positions by account, computes realized/unrealized PnL."""

    def __init__(self):
        self._positions: Dict[str, Dict[str, Position]] = defaultdict(dict)

    def _key(self, account_id: str = "default"):
        return account_id

    def update_from_trade(self, trade: Trade) -> None:
        """Apply a matched trade to both buyer and seller positions."""
        self._ensure_position(trade.buy_account, trade.code)
        self._ensure_position(trade.sell_account, trade.code)

        buy_pos = self._positions[trade.buy_account][trade.code]
        sell_pos = self._positions[trade.sell_account][trade.code]

        new_qty = buy_pos.quantity + trade.quantity
        buy_pos.avg_cost = (
            (buy_pos.cost_basis + trade.price * trade.quantity) / new_qty
            if new_qty else 0
        )
        buy_pos.quantity = new_qty

        sell_qty = sell_pos.quantity - trade.quantity
        sell_pos.realized_pnl += (trade.price - sell_pos.avg_cost) * min(
            trade.quantity, sell_pos.quantity
        )
        sell_pos.quantity = max(0, sell_qty)
        if sell_pos.quantity == 0:
            sell_pos.avg_cost = 0.0

    def update_market_price(self, code: str, price: float) -> None:
        """Refresh unrealized PnL for all accounts holding a given code."""
        for acct in self._positions.values():
            if code in acct:
                acct[code].last_price = price
                acct[code].unrealized_pnl = (price - acct[code].avg_cost) * acct[code].quantity

    def get_position(self, code: str, account_id: str = "default") -> Optional[Position]:
        return self._positions.get(account_id, {}).get(code)

    def get_all_positions(self, account_id: str = "default") -> Dict[str, Position]:
        return self._positions.get(account_id, {})

    def get_total_equity(self, account_id: str = "default") -> float:
        return sum(
            p.market_value for p in self._positions.get(account_id, {}).values()
        )

    def _ensure_position(self, account_id: str, code: str) -> None:
        if code not in self._positions[account_id]:
            self._positions[account_id][code] = Position(
                account_id=account_id, code=code
            )
