#!/usr/bin/env python3
"""Shared TdxClaw bridge HTTP client used by pipeline stages.

Single-process HTTP client with timeout, no parallel calls allowed.
"""

import requests
import json
import subprocess
from typing import Dict, List, Optional


class TdxClawClient:
    """HTTP client for local TdxClaw bridge (localhost:8643)."""

    base_url = "http://localhost:8643"
    timeout = 10

    def ping(self) -> bool:
        """Ping the bridge to check if it's alive."""
        try:
            resp = requests.get(f"{self.base_url}/ping", timeout=self.timeout)
            return resp.status_code == 200
        except Exception:
            return False

    def quotes(self, codes: List[str]) -> Dict:
        """Get real-time quotes for given stock codes.

        Args:
            codes: List of stock codes like ['600519', '000001']
        Returns:
            Dict mapping code -> quote data, empty dict on failure.
        """
        if not codes:
            return {}
        try:
            resp = requests.post(
                f"{self.base_url}/quotes",
                json={"codes": codes},
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                return resp.json()
            return {}
        except Exception:
            return {}

    def get_limit_data(self) -> Dict:
        """Get limit up/down data from bridge.

        Returns:
            Dict with limit_up, limit_down counts and details, empty dict on failure.
        """
        try:
            resp = requests.get(f"{self.base_url}/limit_data", timeout=self.timeout)
            if resp.status_code == 200:
                return resp.json()
            return {}
        except Exception:
            return {}

    def get_sector_data(self) -> Dict:
        """Get sector rankings from bridge.

        Returns:
            Dict with sector list, each with name, tier, limit_up_count, capital_flow.
            Empty dict on failure.
        """
        try:
            resp = requests.get(f"{self.base_url}/sector_data", timeout=self.timeout)
            if resp.status_code == 200:
                return resp.json()
            return {}
        except Exception:
            return {}

    def get_external_data(self, codes: List[str]) -> Dict:
        """Get price/volume/fundamental external factors (F2/F4/F11/F15 etc).

        Args:
            codes: List of stock codes.
        Returns:
            Dict mapping code -> external factor dict, empty dict on failure.
        """
        if not codes:
            return {}
        try:
            resp = requests.post(
                f"{self.base_url}/external_data",
                json={"codes": codes},
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                return resp.json()
            return {}
        except Exception:
            return {}

    def get_consecutive_data(self) -> Dict:
        """Get consecutive board (连板) data from bridge.

        Returns:
            Dict with board distribution (2/3/4/5+ counts), highest board, codes.
            Empty dict on failure.
        """
        try:
            resp = requests.get(f"{self.base_url}/consecutive_data", timeout=self.timeout)
            if resp.status_code == 200:
                return resp.json()
            return {}
        except Exception:
            return {}

    def get_wxd_all(self) -> List[Dict]:
        """Get all A-stock data from wxd_a_all endpoint.

        Returns:
            List of stock dicts with code, name, turnover, volume_ratio etc.
            Empty list on failure.
        """
        try:
            resp = requests.get(f"{self.base_url}/wxd_a_all", timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list):
                    return data
                return []
            return []
        except Exception:
            return []

    def get_market_data(self) -> Dict:
        """Get market-wide data (indices, volumes, etc).

        Returns:
            Dict with market summary data, empty dict on failure.
        """
        try:
            resp = requests.get(f"{self.base_url}/market_data", timeout=self.timeout)
            if resp.status_code == 200:
                return resp.json()
            return {}
        except Exception:
            return {}
