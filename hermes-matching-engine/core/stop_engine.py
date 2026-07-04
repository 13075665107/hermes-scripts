"""Stop-loss engine: monitors positions for stop-loss/take-profit triggers."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .types import Position


@dataclass
class StopTrigger:
    code: str
    trigger_type: str  # "stop_loss" | "take_profit"
    trigger_price: float
    current_price: float


class StopEngine:
    """Watches positions and alerts when stop-loss or take-profit levels are breached."""

    def __init__(self):
        self._stops: Dict[str, dict] = {}  # code -> {stop_loss, take_profit}

    def add_stop(self, code: str, stop_price: Optional[float] = None, tp_price: Optional[float] = None) -> None:
        self._stops[code] = {
            "stop_loss": stop_price,
            "take_profit": tp_price,
        }

    def check_stops(self, current_prices: Dict[str, float]) -> List[StopTrigger]:
        """Return list of triggered stops given current market prices."""
        triggered: List[StopTrigger] = []
        for code, levels in self._stops.items():
            price = current_prices.get(code)
            if price is None:
                continue
            sl = levels.get("stop_loss")
            tp = levels.get("take_profit")
            if sl is not None and price <= sl:
                triggered.append(StopTrigger(code, "stop_loss", sl, price))
            if tp is not None and price >= tp:
                triggered.append(StopTrigger(code, "take_profit", tp, price))
        return triggered

    def remove_stop(self, code: str) -> None:
        self._stops.pop(code, None)
