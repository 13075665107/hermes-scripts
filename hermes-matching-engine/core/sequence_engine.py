"""Sequence engine: unique, sequential order/trade ID generation."""
import threading
from datetime import datetime


class SequenceEngine:
    """Thread-safe monotonic ID generator: ORD-20260704-000001, TRD-20260704-000001."""

    def __init__(self, start: int = 1):
        self._order_counter = start
        self._trade_counter = start
        self._lock = threading.Lock()

    def next_order_id(self) -> str:
        with self._lock:
            ts = datetime.now().strftime("%Y%m%d")
            oid = f"ORD-{ts}-{self._order_counter:06d}"
            self._order_counter += 1
            return oid

    def next_trade_id(self) -> str:
        with self._lock:
            ts = datetime.now().strftime("%Y%m%d")
            tid = f"TRD-{ts}-{self._trade_counter:06d}"
            self._trade_counter += 1
            return tid

    def reset_counter(self, start: int = 1) -> None:
        with self._lock:
            self._order_counter = start
            self._trade_counter = start
