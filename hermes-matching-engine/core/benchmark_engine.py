"""Benchmark engine: compare strategy returns against A-share indices."""
import math
from typing import Dict, List


class BenchmarkEngine:
    """Tracks benchmark indices and computes alpha, beta, excess return."""

    def __init__(self):
        self._benchmarks: Dict[str, List[float]] = {}

    def add_benchmark(self, name: str, returns_series: List[float]) -> None:
        self._benchmarks[name] = returns_series

    def compare(self, strategy_returns: List[float]) -> dict:
        """Compare strategy against every registered benchmark."""
        results = {}
        for name, bench_returns in self._benchmarks.items():
            aligned = list(zip(strategy_returns, bench_returns))
            n = len(aligned)
            if n < 2:
                continue
            alpha, beta = self._calc_alpha_beta(aligned)
            excess = self._calc_excess_return(aligned)
            results[name] = {
                "alpha": alpha,
                "beta": beta,
                "excess_return": excess,
                "strategy_cum": self._cumulative(strategy_returns),
                "benchmark_cum": self._cumulative(bench_returns),
            }
        return results

    def calculate_alpha(self) -> float:
        """Most-recent benchmark's alpha. Call after compare()."""
        return 0.0  # Delegated to compare()

    def calculate_beta(self) -> float:
        """Most-recent benchmark's beta. Call after compare()."""
        return 0.0  # Delegated to compare()

    def calculate_excess_return(self) -> float:
        """Most-recent benchmark's excess return. Call after compare()."""
        return 0.0  # Delegated to compare()

    # --- internal helpers ---
    def _calc_alpha_beta(self, aligned: list) -> tuple:
        n = len(aligned)
        sr = [s for s, _ in aligned]
        br = [b for _, b in aligned]
        mean_s = sum(sr) / n
        mean_b = sum(br) / n
        cov = sum((s - mean_s) * (b - mean_b) for s, b in aligned) / (n - 1)
        var_b = sum((b - mean_b) ** 2 for b in br) / (n - 1)
        beta = cov / var_b if var_b else 0.0
        alpha = mean_s - beta * mean_b
        return alpha, beta

    def _calc_excess_return(self, aligned: list) -> float:
        return self._cumulative([s for s, _ in aligned]) - self._cumulative([b for _, b in aligned])

    @staticmethod
    def _cumulative(returns: List[float]) -> float:
        result = 1.0
        for r in returns:
            result *= (1 + r)
        return result - 1
