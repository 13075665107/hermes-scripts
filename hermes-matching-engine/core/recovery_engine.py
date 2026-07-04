"""Recovery engine: crash recovery via replay of trades from last snapshot."""
from dataclasses import dataclass
from typing import Any, List, Optional

from .types import Trade, Position
from .portfolio_engine import PortfolioEngine
from .audit_engine import AuditEngine


@dataclass
class RecoveryResult:
    success: bool
    trades_replayed: int = 0
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []


class RecoveryEngine:
    """Replays trades from a snapshot forward to recover engine state after a crash."""

    def recover(
        self,
        portfolio: PortfolioEngine,
        audit: AuditEngine,
        last_snapshot: dict,
        trades_since: List[Trade],
    ) -> RecoveryResult:
        """Restore snapshot state, then replay every trade on top."""
        result = RecoveryResult(success=True)
        # Snapshot is pre-loaded by caller — portfolio rehydrated from its state
        for trade in trades_since:
            err = self.replay_trade(portfolio, audit, trade)
            if err:
                result.errors.append(err)
        result.trades_replayed = len(trades_since) - len(result.errors)
        result.success = len(result.errors) == 0
        return result

    def replay_trade(self, portfolio: PortfolioEngine, audit: AuditEngine, trade: Trade) -> Optional[str]:
        try:
            portfolio.update_from_trade(trade)
            audit.log_trade(trade)
            return None
        except Exception as e:
            return f"replay {trade.trade_id}: {e}"

    def verify_state(self, portfolio: PortfolioEngine) -> List[str]:
        """Sanity-check position quantities are non-negative."""
        issues = []
        for acct_id, positions in portfolio._positions.items():
            for code, pos in positions.items():
                if pos.quantity < 0:
                    issues.append(f"acct={acct_id} code={code} qty={pos.quantity}")
        return issues
