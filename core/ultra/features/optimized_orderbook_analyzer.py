"""
Optimized Orderbook Analyzer Feature

High-performance institutional-grade orderbook analysis.
Uses vectorized calculations, incremental updates, and advanced caching.
"""

from dataclasses import dataclass
from typing import Dict, List, Any, Optional, Tuple
import logging
import time
import numpy as np
from functools import lru_cache
import asyncio
from collections import deque

logger = logging.getLogger(__name__)


@dataclass
class OrderbookMetrics:
    """Container for all orderbook analysis metrics."""

    # Core scores
    ofi_score: float  # Order Flow Imbalance (-1 to 1)
    depth_imbalance: float  # Depth imbalance (-1 to 1)
    kyles_lambda: float  # Market impact (0 to 1)
    spread_toxicity: float  # Spread toxicity (0 to 1)
    vacuum_risk: float  # Vacuum risk (0 to 1)
    momentum_surge: float  # Momentum surge (0 to 1)

    # Direction and confidence
    direction: str  # "LONG", "SHORT", or "NEUTRAL"
    confidence: float  # Overall confidence (0 to 1)
    composite_score: float  # Composite signal score (0 to 100)

    # Wall metrics
    bid_wall_strength: float  # Bid wall strength (0 to 1)
    ask_wall_strength: float  # Ask wall strength (0 to 1)

    # Additional metrics
    absorption_score: float  # Liquidity absorption (0 to 1)
    absorption_direction: str  # Direction of absorption
    volume_spike: bool  # Volume spike detected
    spread_compressed: bool  # Spread is compressed
    flow_accelerating: bool  # Order flow accelerating


class OptimizedOrderbookAnalyzer:
    """
    High-performance orderbook analyzer for institutional trading.

    Optimizations:
    - Vectorized numpy calculations
    - Incremental update support
    - LRU caching for expensive operations
    - Async support for real-time processing
    - Memory-efficient data structures
    """

    def __init__(self, cache_ttl: float = 0.1, max_cache_size: int = 1000):
        """Initialize analyzer with performance parameters."""
        self.cache_ttl = cache_ttl
        self.max_cache_size = max_cache_size
        self.cache: Dict[str, Tuple[float, OrderbookMetrics]] = {}

        # Incremental update state
        self.last_orderbook: Dict[str, Any] = {}
        self.last_updates: Dict[str, float] = {}

        # Performance tracking
        self.calculation_times = deque(maxlen=100)

        # Analysis parameters
        self.ofi_levels = 10
        self.depth_levels = 20
        self.wall_threshold = 3.0
        self.spread_threshold = 0.001

        # Pre-allocated arrays for performance
        self._bid_prices = np.zeros(50)
        self._bid_volumes = np.zeros(50)
        self._ask_prices = np.zeros(50)
        self._ask_volumes = np.zeros(50)

    async def analyze_orderbook_async(
        self,
        symbol: str,
        orderbook: Dict[str, Any],
        trades: Optional[List[Dict]] = None,
    ) -> OrderbookMetrics:
        """
        Async version of analyze_orderbook for real-time processing.
        """
        # Run analysis in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.analyze_orderbook, symbol, orderbook, trades
        )

    def analyze_orderbook(
        self,
        symbol: str,
        orderbook: Dict[str, Any],
        trades: Optional[List[Dict]] = None,
    ) -> OrderbookMetrics:
        """
        Analyze orderbook with all optimizations.
        """
        start_time = time.perf_counter()

        # Check cache first
        cache_key = self._get_cache_key(symbol, orderbook)
        if cache_key in self.cache:
            timestamp, metrics = self.cache[cache_key]
            if time.time() - timestamp < self.cache_ttl:
                return metrics

        try:
            # Check for incremental update
            if self._can_update_incremental(symbol, orderbook):
                metrics = self._update_incremental(symbol, orderbook, trades or [])
            else:
                # Full calculation
                metrics = self._calculate_all_metrics_optimized(
                    orderbook.get("bids", []), orderbook.get("asks", []), trades or []
                )

            # Cache results
            self._cache_result(cache_key, metrics)

            # Update performance tracking
            calc_time = time.perf_counter() - start_time
            self.calculation_times.append(calc_time)

            # Store for incremental updates
            self.last_orderbook[symbol] = {
                "bids": orderbook.get("bids", [])[:20],
                "asks": orderbook.get("asks", [])[:20],
            }
            self.last_updates[symbol] = time.time()

            return metrics

        except Exception as e:
            logger.error(f"Orderbook analysis error: {e}")
            return self._neutral_metrics()

    def _calculate_all_metrics_optimized(
        self, bids: List, asks: List, trades: List[Dict]
    ) -> OrderbookMetrics:
        """
        Calculate all metrics using vectorized operations.
        """
        # Convert to numpy arrays for vectorized operations
        bids_array = np.array(bids[:50], dtype=np.float64)
        asks_array = np.array(asks[:50], dtype=np.float64)

        if len(bids_array) == 0 or len(asks_array) == 0:
            return self._neutral_metrics()

        # Extract prices and volumes
        self._bid_prices[: len(bids_array)] = bids_array[:, 0]
        self._bid_volumes[: len(bids_array)] = bids_array[:, 1]
        self._ask_prices[: len(asks_array)] = asks_array[:, 0]
        self._ask_volumes[: len(asks_array)] = asks_array[:, 1]

        # Vectorized calculations
        ofi_score = self._calculate_ofi_vectorized(
            self._bid_prices, self._bid_volumes, self._ask_prices, self._ask_volumes
        )

        depth_imbalance = self._calculate_depth_imbalance_vectorized(
            self._bid_prices, self._bid_volumes, self._ask_prices, self._ask_volumes
        )

        spread_toxicity = self._calculate_spread_toxicity_vectorized(
            self._bid_prices, self._ask_prices
        )

        # Wall detection with vectorized operations
        bid_wall, ask_wall = self._detect_walls_vectorized(
            self._bid_prices, self._bid_volumes, self._ask_prices, self._ask_volumes
        )

        # Other metrics
        kyles_lambda = self._calculate_kyles_lambda_fast(bids, asks, trades)
        vacuum_risk = self._calculate_vacuum_risk_fast(bids, asks)
        momentum_surge = self._calculate_momentum_surge_fast(bids, asks)
        absorption_score, absorption_direction = self._calculate_absorption_fast(
            bids, asks
        )

        # Binary flags
        volume_spike = self._detect_volume_spike_fast(trades)
        spread_compressed = spread_toxicity < self.spread_threshold
        flow_accelerating = abs(ofi_score) > 0.7

        # Composite scoring
        direction, confidence, composite_score = (
            self._calculate_composite_score_optimized(
                ofi_score,
                depth_imbalance,
                kyles_lambda,
                spread_toxicity,
                vacuum_risk,
                momentum_surge,
                bid_wall,
                ask_wall,
            )
        )

        return OrderbookMetrics(
            ofi_score=ofi_score,
            depth_imbalance=depth_imbalance,
            kyles_lambda=kyles_lambda,
            spread_toxicity=spread_toxicity,
            vacuum_risk=vacuum_risk,
            momentum_surge=momentum_surge,
            direction=direction,
            confidence=confidence,
            composite_score=composite_score,
            bid_wall_strength=bid_wall,
            ask_wall_strength=ask_wall,
            absorption_score=absorption_score,
            absorption_direction=absorption_direction,
            volume_spike=volume_spike,
            spread_compressed=spread_compressed,
            flow_accelerating=flow_accelerating,
        )

    def _calculate_ofi_vectorized(
        self,
        bid_prices: Tuple,
        bid_volumes: Tuple,
        ask_prices: Tuple,
        ask_volumes: Tuple,
    ) -> float:
        """
        Vectorized OFI calculation.
        """
        # Convert tuples back to arrays for calculation
        bid_vol = np.array(bid_volumes[: self.ofi_levels])
        ask_vol = np.array(ask_volumes[: self.ofi_levels])

        total_bid = np.sum(bid_vol)
        total_ask = np.sum(ask_vol)

        if total_bid + total_ask == 0:
            return 0.0

        return (total_bid - total_ask) / (total_bid + total_ask)

    def _calculate_depth_imbalance_vectorized(
        self,
        bid_prices: Tuple,
        bid_volumes: Tuple,
        ask_prices: Tuple,
        ask_volumes: Tuple,
    ) -> float:
        """
        Vectorized depth imbalance with level weighting.
        """
        levels = min(self.depth_levels, len(bid_volumes), len(ask_volumes))
        if levels == 0:
            return 0.0

        # Create level weights (higher weight for closer levels)
        weights = np.arange(levels, 0, -1, dtype=np.float64)

        bid_vol = np.array(bid_volumes[:levels])
        ask_vol = np.array(ask_volumes[:levels])

        weighted_bid = np.sum(bid_vol * weights)
        weighted_ask = np.sum(ask_vol * weights)

        if weighted_bid + weighted_ask == 0:
            return 0.0

        return (weighted_bid - weighted_ask) / (weighted_bid + weighted_ask)

    def _calculate_spread_toxicity_vectorized(
        self, bid_prices: np.ndarray, ask_prices: np.ndarray
    ) -> float:
        """
        Vectorized spread toxicity calculation.
        """
        if len(bid_prices) == 0 or len(ask_prices) == 0:
            return 0.0

        best_bid = bid_prices[0]
        best_ask = ask_prices[0]
        mid_price = (best_bid + best_ask) / 2

        if mid_price <= 0:
            return 0.0

        spread_pct = (best_ask - best_bid) / mid_price

        # Check depth near spread
        near_bid_vol = np.sum(self._bid_volumes[:3])
        near_ask_vol = np.sum(self._ask_volumes[:3])

        # Toxicity increases with spread and decreases with depth
        depth_factor = min(near_bid_vol, near_ask_vol) / (
            max(near_bid_vol, near_ask_vol) + 1e-9
        )
        toxicity = min(spread_pct * 20, 1.0)

        if depth_factor < 0.3:
            toxicity = min(toxicity * 1.3, 1.0)

        return toxicity

    def _detect_walls_vectorized(
        self,
        bid_prices: np.ndarray,
        bid_volumes: np.ndarray,
        ask_prices: np.ndarray,
        ask_volumes: np.ndarray,
    ) -> Tuple[float, float]:
        """
        Vectorized wall detection.
        """
        bid_wall = 0.0
        ask_wall = 0.0

        if len(bid_volumes) > 0:
            bid_mean = np.mean(bid_volumes[:10])
            bid_std = np.std(bid_volumes[:10]) + 1e-9
            bid_z_scores = (bid_volumes[:10] - bid_mean) / bid_std
            bid_wall = min(np.max(bid_z_scores) / 2.0, 5.0)

        if len(ask_volumes) > 0:
            ask_mean = np.mean(ask_volumes[:10])
            ask_std = np.std(ask_volumes[:10]) + 1e-9
            ask_z_scores = (ask_volumes[:10] - ask_mean) / ask_std
            ask_wall = min(np.max(ask_z_scores) / 2.0, 5.0)

        return bid_wall, ask_wall

    def _calculate_kyles_lambda_fast(
        self, bids: List, asks: List, trades: List[Dict]
    ) -> float:
        """
        Fast Kyle's Lambda calculation.
        """
        if not trades or not bids or not asks:
            return 0.5

        # Use recent trades only
        recent_trades = trades[-10:] if len(trades) > 10 else trades

        # Calculate price impact
        mid_price = (bids[0][0] + asks[0][0]) / 2
        total_volume = 0.0
        weighted_price_change = 0.0

        for trade in recent_trades:
            volume = trade.get("size", 0)
            price = trade.get("price", mid_price)

            if volume > 0:
                price_change = abs(price - mid_price) / mid_price
                weighted_price_change += price_change * volume
                total_volume += volume

        if total_volume > 0:
            lambda_val = weighted_price_change / total_volume
            return min(lambda_val * 100, 1.0)  # Normalize to 0-1

        return 0.5

    def _calculate_vacuum_risk_fast(self, bids: List, asks: List) -> float:
        """
        Fast vacuum risk calculation.
        """
        if not bids or not asks:
            return 1.0

        # Check for large gaps
        bid_gaps = []
        ask_gaps = []

        for i in range(1, min(10, len(bids))):
            gap = (bids[i - 1][0] - bids[i][0]) / bids[i - 1][0]
            bid_gaps.append(gap)

        for i in range(1, min(10, len(asks))):
            gap = (asks[i][0] - asks[i - 1][0]) / asks[i - 1][0]
            ask_gaps.append(gap)

        if not bid_gaps and not ask_gaps:
            return 0.0

        max_gap = max(bid_gaps + ask_gaps)
        return min(max_gap * 15, 1.0)

    def _calculate_momentum_surge_fast(self, bids: List, asks: List) -> float:
        """
        Fast momentum surge detection.
        """
        if len(bids) < 5 or len(asks) < 5:
            return 0.0

        # Calculate volume ratio between best and 5th level
        bid_volume_ratio = bids[0][1] / (bids[4][1] + 1e-9)
        ask_volume_ratio = asks[0][1] / (asks[4][1] + 1e-9)

        # Surge detected when one side dominates
        surge = max(bid_volume_ratio, ask_volume_ratio) / min(
            bid_volume_ratio, ask_volume_ratio
        )
        return min(surge / 10, 1.0)

    def _calculate_absorption_fast(self, bids: List, asks: List) -> Tuple[float, str]:
        """
        Fast absorption calculation.
        """
        if len(bids) < 3 or len(asks) < 3:
            return 0.0, "NEUTRAL"

        # Compare volume at different levels
        bid_near = sum(b[1] for b in bids[:3])
        bid_far = sum(b[1] for b in bids[3:10]) if len(bids) > 10 else 0
        ask_near = sum(a[1] for a in asks[:3])
        ask_far = sum(a[1] for a in asks[3:10]) if len(asks) > 10 else 0

        # Absorption ratio
        bid_absorption = bid_near / (bid_near + bid_far + 1e-9)
        ask_absorption = ask_near / (ask_near + ask_far + 1e-9)

        # Determine direction
        if bid_absorption > ask_absorption * 1.2:
            return bid_absorption, "BUY"
        elif ask_absorption > bid_absorption * 1.2:
            return ask_absorption, "SELL"
        else:
            return (bid_absorption + ask_absorption) / 2, "NEUTRAL"

    def _detect_volume_spike_fast(self, trades: List[Dict]) -> bool:
        """
        Fast volume spike detection.
        """
        if len(trades) < 10:
            return False

        recent_volumes = [t.get("size", 0) for t in trades[-10:]]
        avg_volume = np.mean(recent_volumes)
        latest_volume = trades[-1].get("size", 0)

        return latest_volume > avg_volume * 3

    def _calculate_composite_score_optimized(
        self,
        ofi_score: float,
        depth_imbalance: float,
        kyles_lambda: float,
        spread_toxicity: float,
        vacuum_risk: float,
        momentum_surge: float,
        bid_wall: float,
        ask_wall: float,
    ) -> Tuple[str, float, float]:
        """
        Optimized composite score calculation.
        """
        # Weighted components
        flow_score = (ofi_score * 0.4 + depth_imbalance * 0.3) * 100
        impact_score = kyles_lambda * 20
        risk_score = (spread_toxicity + vacuum_risk) * -15
        momentum_score = momentum_surge * 10
        wall_score = (bid_wall - ask_wall) * 5

        # Composite score
        composite = flow_score + impact_score + risk_score + momentum_score + wall_score
        composite = max(0, min(100, composite))

        # Direction and confidence
        if composite > 60:
            direction = "LONG" if ofi_score > 0 else "SHORT"
            confidence = min((composite - 50) / 50, 1.0)
        elif composite < 40:
            direction = "SHORT" if ofi_score < 0 else "LONG"
            confidence = min((50 - composite) / 50, 1.0)
        else:
            direction = "NEUTRAL"
            confidence = 0.5

        return direction, confidence, composite

    def _can_update_incremental(self, symbol: str, orderbook: Dict[str, Any]) -> bool:
        """
        Check if we can do incremental update.
        """
        if symbol not in self.last_orderbook:
            return False

        # Check if only top levels changed
        old_bids = self.last_orderbook[symbol].get("bids", [])[:5]
        old_asks = self.last_orderbook[symbol].get("asks", [])[:5]
        new_bids = orderbook.get("bids", [])[:5]
        new_asks = orderbook.get("asks", [])[:5]

        # If more than 50% changed, do full calculation
        bid_changes = sum(
            1
            for old, new in zip(old_bids, new_bids)
            if abs(old[0] - new[0]) / old[0] > 0.001
        )
        ask_changes = sum(
            1
            for old, new in zip(old_asks, new_asks)
            if abs(old[0] - new[0]) / old[0] > 0.001
        )

        return (bid_changes + ask_changes) < 5

    def _update_incremental(
        self, symbol: str, orderbook: Dict[str, Any], trades: List[Dict]
    ) -> OrderbookMetrics:
        """
        Perform incremental update (faster than full recalculation).
        """
        # For now, fall back to full calculation
        # Incremental updates planned for future optimization
        return self._calculate_all_metrics_optimized(
            orderbook.get("bids", []), orderbook.get("asks", []), trades
        )

    def _get_cache_key(self, symbol: str, orderbook: Dict[str, Any]) -> str:
        """
        Generate cache key from orderbook data.
        """
        # Use only top levels for cache key to improve hit rate
        top_bids = tuple((p, v) for p, v in orderbook.get("bids", [])[:5])
        top_asks = tuple((p, v) for p, v in orderbook.get("asks", [])[:5])
        return f"{symbol}_{hash((top_bids, top_asks))}"

    def _cache_result(self, cache_key: str, metrics: OrderbookMetrics):
        """
        Cache results with size management.
        """
        # Remove old entries if cache is full
        if len(self.cache) >= self.max_cache_size:
            oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k][0])
            del self.cache[oldest_key]

        self.cache[cache_key] = (time.time(), metrics)

    def _neutral_metrics(self) -> OrderbookMetrics:
        """
        Return neutral metrics for error cases.
        """
        return OrderbookMetrics(
            ofi_score=0.0,
            depth_imbalance=0.0,
            kyles_lambda=0.5,
            spread_toxicity=0.5,
            vacuum_risk=0.5,
            momentum_surge=0.0,
            direction="NEUTRAL",
            confidence=0.0,
            composite_score=50.0,
            bid_wall_strength=0.0,
            ask_wall_strength=0.0,
            absorption_score=0.0,
            absorption_direction="NEUTRAL",
            volume_spike=False,
            spread_compressed=False,
            flow_accelerating=False,
        )

    def get_performance_stats(self) -> Dict[str, float]:
        """
        Get performance statistics.
        """
        if not self.calculation_times:
            return {}

        times = list(self.calculation_times)
        return {
            "avg_calculation_time_ms": np.mean(times) * 1000,
            "max_calculation_time_ms": np.max(times) * 1000,
            "min_calculation_time_ms": np.min(times) * 1000,
            "cache_size": len(self.cache),
            "cache_hit_rate": getattr(self, "_cache_hits", 0)
            / max(getattr(self, "_cache_requests", 1), 1),
        }


# Factory function
def create_optimized_analyzer(**kwargs) -> OptimizedOrderbookAnalyzer:
    """Create and return an optimized orderbook analyzer."""
    return OptimizedOrderbookAnalyzer(**kwargs)
