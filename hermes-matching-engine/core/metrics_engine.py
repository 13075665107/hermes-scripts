"""Performance metrics: Sharpe ratio, max drawdown, win rate, profit factor, daily returns."""
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Optional

from .types import Trade


@dataclass
class MetricsSummary:
    sharpe: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    total_pnl: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0


class MetricsEngine:
    """Computes strategy performance metrics from trade and daily-PnL records."""

    def __init__(self, risk_free_rate: float = 0.03):
        self._risk_free = risk_free_rate
        self._trades: List[Trade] = []
        self._pnls: List[float] = []
        self._daily_returns: List[float] = []
        self._trade_pnls: List[float] = []

    def record_trade(self, trade: Trade, pnl: float = 0.0) -> None:
        self._trades.append(trade)
        self._trade_pnls.append(pnl)

    def record_daily_pnl(self, date: date, pnl: float) -> None:
        self._pnls.append(pnl)
        if self._daily_returns:
            prev = sum(self._daily_returns)
            if prev:
                self._daily_returns.append(pnl / prev)
            else:
                self._daily_returns.append(0.0)
        else:
            self._daily_returns.append(0.0)

    def get_sharpe(self) -> float:
        if len(self._daily_returns) < 2:
            return 0.0
        avg_ret = sum(self._daily_returns) / len(self._daily_returns)
        variance = sum((r - avg_ret) ** 2 for r in self._daily_returns) / (len(self._daily_returns) - 1)
        std = math.sqrt(variance) if variance > 0 else 0.0
        if std == 0:
            return 0.0
        daily_rf = self._risk_free / 252
        return (avg_ret - daily_rf) / std * math.sqrt(252)

    def get_max_drawdown(self) -> float:
        peak = 0.0
        max_dd = 0.0
        for pnl in self._pnls:
            peak = max(peak, pnl)
            if peak > 0:
                max_dd = min(max_dd, (pnl - peak) / peak)
        return abs(max_dd)

    def get_win_rate(self) -> float:
        winners = sum(1 for p in self._trade_pnls if p > 0)
        return winners / len(self._trade_pnls) if self._trade_pnls else 0.0

    def get_profit_factor(self) -> float:
        gross_profit = sum(p for p in self._trade_pnls if p > 0)
        gross_loss = abs(sum(p for p in self._trade_pnls if p < 0))
        return gross_profit / gross_loss if gross_loss else float("inf")

    def get_summary(self) -> MetricsSummary:
        return MetricsSummary(
            sharpe=self.get_sharpe(),
            max_drawdown=self.get_max_drawdown(),
            win_rate=self.get_win_rate(),
            profit_factor=self.get_profit_factor(),
            total_pnl=sum(self._trade_pnls),
            total_trades=len(self._trade_pnls),
            winning_trades=sum(1 for p in self._trade_pnls if p > 0),
            losing_trades=sum(1 for p in self._trade_pnls if p < 0),
        )
