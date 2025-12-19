"""
Streamlined Orderbook Analyzer Feature

Consolidated institutional-grade orderbook analysis.
Calculates all metrics in one pass with caching for optimal performance.
"""

from dataclasses import dataclass
from typing import Dict, List, Any, Optional
import logging
import time
import numpy as np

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


class StreamlinedOrderbookAnalyzer:
    """
    Consolidated orderbook analyzer for institutional trading.

    Replaces 10+ separate analysis layers with a single, efficient calculation.
    All metrics are computed once per update and cached to avoid redundant work.
    """

    def __init__(self, cache_ttl: float = 0.1):
        """Initialize analyzer with cache TTL in seconds."""
        self.cache_ttl = cache_ttl
        self.cache: Dict[str, tuple] = {}  # symbol -> (timestamp, metrics)

        # Analysis parameters
        self.ofi_levels = 10  # Levels for OFI calculation
        self.depth_levels = 20  # Levels for depth analysis
        self.wall_threshold = 3.0  # Minimum size ratio for wall detection
        self.spread_threshold = 0.001  # Threshold for spread toxicity

        # Direction cooldown to prevent conflicting signals
        self.last_direction: Dict[str, str] = {}  # symbol -> last direction
        self.last_direction_time: Dict[str, float] = {}  # symbol -> timestamp
        self.direction_cooldown = (
            30.0  # 30 seconds cooldown between opposite directions
        )

    def analyze_orderbook(
        self,
        symbol: str,
        orderbook: Dict[str, Any],
        trades: Optional[List[Dict]] = None,
    ) -> OrderbookMetrics:
        """
        Analyze orderbook and return all institutional metrics.

        Args:
            symbol: Trading symbol
            orderbook: Orderbook data with bids/asks
            trades: Recent trades for Kyle's Lambda (optional)

        Returns:
            OrderbookMetrics with all calculated values
        """
        # Check cache first
        cache_key = f"{symbol}_{hash(str(orderbook))}"
        if cache_key in self.cache:
            timestamp, metrics = self.cache[cache_key]
            if time.time() - timestamp < self.cache_ttl:
                # Apply cooldown check even for cached results
                current_time = time.time()
                if symbol in self.last_direction and symbol in self.last_direction_time:
                    last_dir = self.last_direction[symbol]
                    last_time = self.last_direction_time[symbol]

                    # If we're in cooldown for opposite direction, return neutral
                    if (
                        metrics.direction != "NEUTRAL"
                        and last_dir != "NEUTRAL"
                        and metrics.direction != last_dir
                        and current_time - last_time < self.direction_cooldown
                    ):
                        logger.warning(
                            f"🚫 Cached direction change blocked for {symbol}: {last_dir} -> {metrics.direction} "
                            f"(cooldown: {self.direction_cooldown - (current_time - last_time):.1f}s remaining)"
                        )
                        # Return neutral metrics
                        neutral = self._neutral_metrics()
                        neutral.composite_score = 0.0
                        neutral.confidence = 0.0
                        return neutral
                return metrics

        try:
            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if not bids or not asks:
                return self._neutral_metrics()

            # Calculate all metrics
            metrics = self._calculate_all_metrics(bids, asks, trades or [])

            # Cache results
            self.cache[cache_key] = (time.time(), metrics)

            return metrics

        except Exception as e:
            logger.error(f"Orderbook analysis error: {e}")
            return self._neutral_metrics()

    def _calculate_all_metrics(
        self, bids: List, asks: List, trades: List[Dict]
    ) -> OrderbookMetrics:
        """Calculate all orderbook metrics in one pass."""

        # 1. Order Flow Imbalance (OFI)
        ofi_score = self._calculate_ofi(bids, asks)

        # 2. Depth Imbalance
        depth_imbalance = self._calculate_depth_imbalance(bids, asks)

        # 3. Kyle's Lambda (market impact)
        kyles_lambda = self._calculate_kyles_lambda(bids, asks, trades)

        # 4. Wall Detection
        bid_wall, ask_wall = self._detect_walls(bids, asks)

        # 5. Spread Toxicity
        spread_toxicity = self._calculate_spread_toxicity(bids, asks)

        # 6. Vacuum Risk
        vacuum_risk = self._calculate_vacuum_risk(bids, asks)

        # 7. Momentum Surge
        momentum_surge, surge_direction = self._calculate_momentum_surge(bids, asks)

        # 8. Absorption Detection
        absorption_score, absorption_direction = self._calculate_absorption(bids, asks)

        # 9. Volume and spread checks
        volume_spike = self._detect_volume_spike(trades)
        spread_compressed = self._is_spread_compressed(bids, asks)
        flow_accelerating = self._is_flow_accelerating(ofi_score)

        # 10. Composite scoring
        direction, confidence, composite_score = self._calculate_composite_score(
            ofi_score,
            depth_imbalance,
            kyles_lambda,
            spread_toxicity,
            vacuum_risk,
            momentum_surge,
            bid_wall,
            ask_wall,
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

    def _calculate_ofi(self, bids: List, asks: List) -> float:
        """Calculate Order Flow Imbalance."""
        bid_volume = sum(b[1] for b in bids[: self.ofi_levels])
        ask_volume = sum(a[1] for a in asks[: self.ofi_levels])

        if bid_volume + ask_volume == 0:
            return 0.0

        return (bid_volume - ask_volume) / (bid_volume + ask_volume)

    def _calculate_depth_imbalance(self, bids: List, asks: List) -> float:
        """Calculate depth imbalance across multiple levels."""
        bid_depth = sum((i + 1) * b[1] for i, b in enumerate(bids[: self.depth_levels]))
        ask_depth = sum((i + 1) * a[1] for i, a in enumerate(asks[: self.depth_levels]))

        if bid_depth + ask_depth == 0:
            return 0.0

        return (bid_depth - ask_depth) / (bid_depth + ask_depth)

    def _calculate_kyles_lambda(
        self, bids: List, asks: List, trades: List[Dict]
    ) -> float:
        """Calculate Kyle's Lambda (market impact metric)."""
        if not trades:
            return 0.5  # Neutral value

        mid_price = (bids[0][0] + asks[0][0]) / 2
        total_volume = sum(float(t.get("amount", 0)) for t in trades)

        if total_volume == 0:
            return 0.5

        # Price impact per unit volume
        price_changes = [abs(float(t.get("price", 0)) - mid_price) for t in trades]
        avg_impact = np.mean(price_changes) if price_changes else 0

        # Normalize to 0-1 scale
        return min(1.0, avg_impact * 1000 / total_volume)

    def _detect_walls(self, bids: List, asks: List) -> tuple:
        """Detect significant bid/ask walls."""
        # Calculate average order size
        avg_bid = np.mean([b[1] for b in bids[:5]]) if bids else 0
        avg_ask = np.mean([a[1] for a in asks[:5]]) if asks else 0

        # Detect walls (orders > threshold times average)
        bid_wall = (
            max(0, min(1, (bids[0][1] / avg_bid - 1) / self.wall_threshold))
            if avg_bid > 0
            else 0
        )
        ask_wall = (
            max(0, min(1, (asks[0][1] / avg_ask - 1) / self.wall_threshold))
            if avg_ask > 0
            else 0
        )

        return bid_wall, ask_wall

    def _calculate_spread_toxicity(self, bids: List, asks: List) -> float:
        """Calculate spread toxicity."""
        if not bids or not asks:
            return 0.5

        spread = asks[0][0] - bids[0][0]
        mid_price = (bids[0][0] + asks[0][0]) / 2
        spread_pct = spread / mid_price

        # Toxic if spread is wide relative to price
        return min(1.0, spread_pct / self.spread_threshold)

    def _calculate_vacuum_risk(self, bids: List, asks: List) -> float:
        """Calculate vacuum risk (low liquidity zones)."""
        if len(bids) < 10 or len(asks) < 10:
            return 0.5

        # Check for large price gaps with low volume
        bid_gaps = [bids[i][0] - bids[i + 1][0] for i in range(min(9, len(bids) - 1))]
        ask_gaps = [asks[i + 1][0] - asks[i][0] for i in range(min(9, len(asks) - 1))]

        max_gap = max(max(bid_gaps), max(ask_gaps))
        avg_gap = np.mean(bid_gaps + ask_gaps)

        # High risk if gaps are significantly larger than average
        return min(1.0, max_gap / (avg_gap * 3) if avg_gap > 0 else 0)

    def _calculate_momentum_surge(self, bids: List, asks: List) -> tuple:
        """Calculate momentum surge from orderbook imbalance."""
        if len(bids) < 5 or len(asks) < 5:
            return 0.0, "NEUTRAL"

        # Compare near vs far order flow
        near_imbalance = self._calculate_ofi(bids[:3], asks[:3])
        far_imbalance = self._calculate_ofi(bids[3:10], asks[3:10])

        surge = abs(near_imbalance - far_imbalance)
        direction = "LONG" if near_imbalance > far_imbalance else "SHORT"

        return min(1.0, surge * 2), direction

    def _calculate_absorption(self, bids: List, asks: List) -> tuple:
        """Detect liquidity absorption."""
        if len(bids) < 10 or len(asks) < 10:
            return 0.0, "NEUTRAL"

        # Check if large orders are being absorbed
        bid_sizes = [b[1] for b in bids[:10]]
        ask_sizes = [a[1] for a in asks[:10]]

        bid_std = np.std(bid_sizes) if len(bid_sizes) > 1 else 0
        ask_std = np.std(ask_sizes) if len(ask_sizes) > 1 else 0

        # High absorption if size variance is low (orders being eaten)
        absorption = 1 - min(bid_std, ask_std) / (np.mean(bid_sizes + ask_sizes) + 1e-6)
        direction = "BUY" if bid_std < ask_std else "SELL"

        return max(0, absorption), direction

    def _detect_volume_spike(self, trades: List[Dict]) -> bool:
        """Detect volume spike in recent trades."""
        if not trades:
            return False

        volumes = [float(t.get("amount", 0)) for t in trades]
        if len(volumes) < 2:
            return False

        avg_volume = np.mean(volumes[:-1]) if len(volumes) > 1 else 0
        latest_volume = volumes[-1]

        return latest_volume > avg_volume * 2 if avg_volume > 0 else False

    def _is_spread_compressed(self, bids: List, asks: List) -> bool:
        """Check if spread is unusually tight."""
        if not bids or not asks:
            return False

        spread = asks[0][0] - bids[0][0]
        mid_price = (bids[0][0] + asks[0][0]) / 2
        spread_pct = spread / mid_price

        return spread_pct < self.spread_threshold * 0.5

    def _is_flow_accelerating(self, ofi_score: float) -> bool:
        """Check if order flow is accelerating."""
        return abs(ofi_score) > 0.3

    def _calculate_composite_score(
        self,
        ofi: float,
        depth: float,
        kyles: float,
        spread: float,
        vacuum: float,
        momentum: float,
        bid_wall: float,
        ask_wall: float,
    ) -> tuple:
        """Calculate composite signal score and direction."""

        # Directional score: Only signed metrics contribute to direction
        directional_score = (
            ofi * 80 + depth * 50
        )  # Increased multipliers for higher scores

        # Quality score: Unsigned metrics affect confidence but not direction
        quality_score = (
            (1 - spread) * 15  # Tight spread is good
            + (1 - vacuum) * 10  # Low vacuum risk
            + momentum * 10  # Momentum
        )

        # Adjust for walls (directional) - symmetric impact
        if bid_wall > 0.5:
            directional_score += 20
        if ask_wall > 0.5:
            directional_score -= 20

        # Normalize directional strength to [-1, 1]
        # IMPORTANT: Neutral directional_score must NOT imply a strong signal.
        directional_strength = max(-1.0, min(1.0, directional_score / 15.0))

        # Market quality (0..1) where 1 is best:
        # - low spread toxicity
        # - low vacuum risk
        # - low market impact (Kyle's lambda)
        # - momentum present but not dominating
        quality = (
            (1.0 - max(0.0, min(1.0, spread))) * 0.35
            + (1.0 - max(0.0, min(1.0, vacuum))) * 0.25
            + (1.0 - max(0.0, min(1.0, kyles))) * 0.20
            + max(0.0, min(1.0, momentum)) * 0.20
        )
        quality = max(0.0, min(1.0, quality))

        # Edge score combines directional strength with market quality.
        edge = abs(directional_strength) * quality
        composite = max(
            0.0, min(100.0, edge * 250.0)
        )  # Increased multiplier for higher scores

        # Determine direction only when directional strength is meaningful
        if directional_strength >= 0.20:
            direction = "LONG"
        elif directional_strength <= -0.20:
            direction = "SHORT"
        else:
            direction = "NEUTRAL"

        # Apply direction cooldown to prevent conflicting signals
        current_time = time.time()
        if symbol in self.last_direction and symbol in self.last_direction_time:
            last_dir = self.last_direction[symbol]
            last_time = self.last_direction_time[symbol]

            # Check if we're trying to switch direction within cooldown
            if (
                direction != "NEUTRAL"
                and last_dir != "NEUTRAL"
                and direction != last_dir
                and current_time - last_time < self.direction_cooldown
            ):
                logger.warning(
                    f"🚫 Direction change blocked for {symbol}: {last_dir} -> {direction} "
                    f"(cooldown: {self.direction_cooldown - (current_time - last_time):.1f}s remaining)"
                )
                direction = "NEUTRAL"

        # Update direction tracking
        if direction != "NEUTRAL":
            self.last_direction[symbol] = direction
            self.last_direction_time[symbol] = current_time

        confidence = max(0.0, min(1.0, edge))

        # Debug logging for direction calculation
        logger.debug(
            f"Direction calc: OFI={ofi:.3f}, Depth={depth:.3f}, "
            f"DirScore={directional_score:.1f}, DirStr={directional_strength:.3f}, "
            f"Quality={quality:.3f}, Edge={edge:.3f}, Composite={composite:.1f}, "
            f"Direction={direction}"
        )

        # Info logging for actual trading decisions
        if direction != "NEUTRAL":
            logger.info(
                f"🧭 DIRECTION SIGNAL: {direction} | "
                f"OFI={ofi:.3f} ({'Bullish' if ofi > 0 else 'Bearish'}) | "
                f"Depth={depth:.3f} ({'Bullish' if depth > 0 else 'Bearish'}) | "
                f"Confidence={confidence:.2f} | Score={composite:.1f}"
            )

        return direction, confidence, composite

    def _neutral_metrics(self) -> OrderbookMetrics:
        """Return neutral metrics for error cases."""
        return OrderbookMetrics(
            ofi_score=0.0,
            depth_imbalance=0.0,
            kyles_lambda=0.5,
            spread_toxicity=0.5,
            vacuum_risk=0.5,
            momentum_surge=0.0,
            direction="NEUTRAL",
            confidence=0.0,
            composite_score=0.0,
            bid_wall_strength=0.0,
            ask_wall_strength=0.0,
            absorption_score=0.0,
            absorption_direction="NEUTRAL",
            volume_spike=False,
            spread_compressed=False,
            flow_accelerating=False,
        )
