"""
L2 Orderbook Analysis Feature

Institutional-grade market microstructure analysis.
Uses streamlined analyzer for all orderbook metrics.
"""

from typing import Dict, List, Tuple, Optional
import logging
import numpy as np
from dataclasses import dataclass
import time

from .streamlined_orderbook_analyzer import (
    StreamlinedOrderbookAnalyzer,
    OrderbookMetrics,
)

logger = logging.getLogger(__name__)


class OrderbookAnalyzer:
    """
    L2 Orderbook analyzer for institutional trading signals.

    Uses the streamlined analyzer to compute all metrics in one pass.
    """

    def __init__(self, config: Dict):
        """Initialize orderbook analyzer with streamlined backend."""
        self.config = config
        self.streamlined = StreamlinedOrderbookAnalyzer(
            cache_ttl=float(config.get("orderbook_cache_ttl", 0.1))
        )

        # Legacy parameters for compatibility
        self.min_orderbook_levels = int(config.get("min_orderbook_levels", 20))
        self.imbalance_threshold = float(config.get("imbalance_threshold", 0.3))
        self.wall_threshold = float(config.get("wall_threshold", 2.0))
        self.spread_toxicity_threshold = float(
            config.get("spread_toxicity_threshold", 0.05)
        )

    def analyze(
        self, symbol: str, orderbook: Dict, trades: Optional[List[Dict]] = None
    ) -> OrderbookMetrics:
        """
        Analyze orderbook using streamlined analyzer.

        Args:
            symbol: Trading symbol
            orderbook: Orderbook data with bids/asks
            trades: Recent trades (optional)

        Returns:
            OrderbookMetrics with all calculated values
        """
        return self.streamlined.analyze_orderbook(symbol, orderbook, trades)

    # Legacy methods for backward compatibility
    def calculate_imbalance(self, bids: List, asks: List, levels: int = 10) -> float:
        """Calculate orderbook imbalance (legacy method)."""
        orderbook = {"bids": bids, "asks": asks}
        metrics = self.streamlined.analyze_orderbook("legacy", orderbook)
        return metrics.ofi_score

    def detect_walls(self, orders: List, levels: int = 10) -> Tuple[float, float]:
        """Detect walls (legacy method)."""
        if not orders:
            return 0.0, 0.0

        # Determine if bids or asks
        is_bids = orders[0][0] < (orders[-1][0] if orders else 0)

        if is_bids:
            orderbook = {"bids": orders, "asks": []}
            metrics = self.streamlined.analyze_orderbook("legacy", orderbook)
            return metrics.bid_wall_strength * 100, 0.0
        else:
            orderbook = {"bids": [], "asks": orders}
            metrics = self.streamlined.analyze_orderbook("legacy", orderbook)
            return metrics.ask_wall_strength * 100, 0.0

    def calculate_spread_toxicity(self, bids: List, asks: List) -> float:
        """Calculate spread toxicity (legacy method)."""
        orderbook = {"bids": bids, "asks": asks}
        metrics = self.streamlined.analyze_orderbook("legacy", orderbook)
        return metrics.spread_toxicity

    def calculate_vacuum_risk(self, bids: List, asks: List) -> float:
        """Calculate vacuum risk (legacy method)."""
        orderbook = {"bids": bids, "asks": asks}
        metrics = self.streamlined.analyze_orderbook("legacy", orderbook)
        return metrics.vacuum_risk

    def calculate_depth_gradient(self, bids: List, asks: List) -> float:
        """Calculate depth gradient (legacy method)."""
        orderbook = {"bids": bids, "asks": asks}
        metrics = self.streamlined.analyze_orderbook("legacy", orderbook)
        return metrics.depth_imbalance

    def assess_vacuum_risk(self, bids: List, asks: List) -> float:
        """Alias for calculate_vacuum_risk (legacy compatibility)."""
        return self.calculate_vacuum_risk(bids, asks)
