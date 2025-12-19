"""
FATDOG Directional Bias Generator
Real-time directional signal generation using OFI and depth analysis

Implements institutional-grade directional bias detection:
- Order Flow Imbalance (OFI) with L2 enhancement
- Multi-layer depth analysis with exponential weighting
- Spread dynamics and toxicity detection
- Volume-weighted pressure indicators
- Real-time signal classification

Based on market microstructure research and high-frequency trading principles
"""

import asyncio
import time
import numpy as np
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any, Union
import logging

logger = logging.getLogger(__name__)


class SignalDirection(Enum):
    STRONG_BULLISH = "strong_bullish"
    BULLISH = "bullish"
    NEUTRAL = "neutral"
    BEARISH = "bearish"
    STRONG_BEARISH = "strong_bearish"


class SignalStrength(Enum):
    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"
    EXTREME = "extreme"


@dataclass
class DirectionalBias:
    """Comprehensive directional bias analysis"""

    symbol: str = ""
    timestamp: datetime = field(default_factory=datetime.now)

    # Primary Signals
    direction_bias: SignalDirection = SignalDirection.NEUTRAL
    signal_strength: SignalStrength = SignalStrength.WEAK
    confidence_level: float = 0.0

    # Core Metrics
    ofi_score: float = 0.0
    depth_imbalance: float = 0.0
    pressure_imbalance: float = 0.0
    spread_toxicity: float = 0.0

    # Advanced Metrics
    volume_weighted_bias: float = 0.0
    institutional_pressure: float = 0.0
    liquidity_absorption: float = 0.0
    microstructure_signal: float = 0.0

    # Signal Components
    buying_pressure: float = 0.0
    selling_pressure: float = 0.0
    wall_strength_bid: float = 0.0
    wall_strength_ask: float = 0.0

    # Risk Metrics
    signal_reliability: float = 0.0
    volatility_adjustment: float = 0.0
    execution_risk: float = 0.0

    # Trade Recommendations
    recommended_action: str = "hold"
    entry_probability: float = 0.0
    stop_loss_distance: float = 0.0
    take_profit_distance: float = 0.0


class DirectionalBiasGenerator:
    """
    High-performance directional bias generator

    Features:
    - Sub-millisecond OFI calculation
    - Multi-layer depth analysis (200 levels)
    - Real-time signal classification
    - Institutional-grade confidence scoring
    - Adaptive threshold adjustment
    """

    def __init__(
        self,
        history_size: int = 500,
        signal_threshold: float = 0.12,
        confidence_threshold: float = 65.0,
    ):
        """
        Initialize directional bias generator

        Args:
            history_size: Signal history for trend analysis
            signal_threshold: Minimum signal strength threshold
            confidence_threshold: Minimum confidence for action
        """
        # Data storage
        self.signal_history: deque = deque(maxlen=history_size)
        self.ofi_history: deque = deque(maxlen=100)
        self.depth_history: deque = deque(maxlen=100)

        # Configuration (research-backed)
        self.signal_threshold = signal_threshold
        self.confidence_threshold = confidence_threshold

        # OFI calculation parameters
        self.ofi_levels = [1, 5, 10, 20]  # Multiple OFI calculations
        self.ofi_weights = np.array([0.4, 0.3, 0.2, 0.1])  # Level importance

        # Depth analysis parameters
        self.depth_levels = [5, 10, 20, 50, 100, 200]
        self.depth_weights = self._generate_exponential_weights(len(self.depth_levels))

        # Signal classification parameters
        self.extreme_threshold = 0.25
        self.strong_threshold = 0.18
        self.moderate_threshold = 0.12
        self.weak_threshold = 0.06

        # Adaptive thresholds
        self.volatility_adjustment_factor = 1.0
        self.market_regime = "normal"
        self.last_adjustment = datetime.now()

        # Performance metrics
        self.total_signals_generated = 0
        self.high_confidence_signals = 0
        self.accuracy_tracking = deque(maxlen=50)

        logger.info(
            "🚀 Directional Bias Generator initialized with institutional algorithms"
        )

    def _generate_exponential_weights(self, levels: int) -> np.ndarray:
        """Generate exponential decay weights for depth levels"""
        weights = np.exp(-np.linspace(0, 3, levels))
        return weights / np.sum(weights)

    async def generate_directional_bias(
        self,
        orderbook: Dict[str, Any],
        symbol: str = "",
        additional_context: Optional[Dict] = None,
    ) -> DirectionalBias:
        """
        Generate comprehensive directional bias from orderbook data

        Args:
            orderbook: Real-time orderbook data
            symbol: Trading symbol
            additional_context: Additional market context

        Returns:
            DirectionalBias: Complete directional analysis
        """
        start_time = time.perf_counter()

        try:
            # Validate input
            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if not bids or not asks:
                return self._create_neutral_signal(symbol, "No orderbook data")

            # Create bias object
            bias = DirectionalBias(symbol=symbol, timestamp=datetime.now())

            # Core calculations (optimized order)
            bias.ofi_score = await self._calculate_enhanced_ofi(bids, asks)
            bias.depth_imbalance = await self._calculate_multi_layer_depth_imbalance(
                bids, asks
            )
            bias.pressure_imbalance = await self._calculate_volume_weighted_pressure(
                bids, asks
            )
            bias.spread_toxicity = await self._calculate_spread_toxicity(bids, asks)

            # Advanced metrics
            bias.volume_weighted_bias = await self._calculate_volume_weighted_bias(
                bids, asks
            )
            bias.institutional_pressure = await self._detect_institutional_pressure(
                bids, asks
            )
            bias.liquidity_absorption = await self._calculate_liquidity_absorption(
                bids, asks
            )
            bias.microstructure_signal = await self._calculate_microstructure_signal(
                bids, asks
            )

            # Component analysis
            bias.buying_pressure, bias.selling_pressure = (
                await self._calculate_pressure_components(bids, asks)
            )
            bias.wall_strength_bid, bias.wall_strength_ask = (
                await self._detect_wall_strength(bids, asks)
            )

            # Risk metrics
            bias.signal_reliability = await self._calculate_signal_reliability(bias)
            bias.volatility_adjustment = await self._calculate_volatility_adjustment(
                bids, asks
            )
            bias.execution_risk = await self._calculate_execution_risk(bias, bids, asks)

            # Signal classification
            await self._classify_directional_signal(bias)
            await self._calculate_confidence_level(bias)
            await self._generate_trade_recommendations(bias)

            # Update tracking
            self.signal_history.append(bias)
            self.ofi_history.append(bias.ofi_score)
            self.depth_history.append(bias.depth_imbalance)
            self.total_signals_generated += 1

            # Adaptive threshold adjustment
            await self._update_adaptive_thresholds()

            # Performance tracking
            processing_time = (time.perf_counter() - start_time) * 1000
            if processing_time > 2.0:  # Alert if > 2ms
                logger.warning(
                    f"Directional bias generation took {processing_time:.2f}ms for {symbol}"
                )

            return bias

        except Exception as e:
            logger.error(f"Directional bias generation failed for {symbol}: {e}")
            return self._create_neutral_signal(symbol, f"Analysis error: {e}")

    async def _calculate_enhanced_ofi(self, bids: List, asks: List) -> float:
        """
        Enhanced Order Flow Imbalance with multi-level analysis

        OFI = Σ(Volume_bid_i - Volume_ask_i) * weight_i
        Positive = Buying pressure, Negative = Selling pressure
        """
        try:
            ofi_scores = []

            for levels in self.ofi_levels:
                if len(bids) >= levels and len(asks) >= levels:
                    # Calculate volume at specified levels
                    bid_volume = sum(float(b[1]) for b in bids[:levels])
                    ask_volume = sum(float(a[1]) for a in asks[:levels])
                    total_volume = bid_volume + ask_volume

                    if total_volume > 0:
                        ofi = (bid_volume - ask_volume) / total_volume
                        ofi_scores.append(ofi)

            if ofi_scores:
                # Weighted combination of multi-level OFI
                ofi_array = np.array(ofi_scores)
                weighted_ofi = np.sum(ofi_array * self.ofi_weights[: len(ofi_scores)])
                return float(weighted_ofi)

            return 0.0

        except Exception as e:
            logger.debug(f"Enhanced OFI calculation failed: {e}")
            return 0.0

    async def _calculate_multi_layer_depth_imbalance(
        self, bids: List, asks: List
    ) -> float:
        """
        Multi-layer depth imbalance with exponential weighting

        Analyzes depth distribution across multiple levels to detect
        institutional accumulation or distribution patterns
        """
        try:
            depth_imbalances = []

            for i, levels in enumerate(self.depth_levels):
                if len(bids) >= levels and len(asks) >= levels:
                    # Calculate weighted depth (price * volume)
                    bid_depth = sum(float(b[0]) * float(b[1]) for b in bids[:levels])
                    ask_depth = sum(float(a[0]) * float(a[1]) for a in asks[:levels])
                    total_depth = bid_depth + ask_depth

                    if total_depth > 0:
                        imbalance = (bid_depth - ask_depth) / total_depth
                        depth_imbalances.append(imbalance)

            if depth_imbalances:
                # Exponential weighting for level importance
                imbalance_array = np.array(depth_imbalances)
                weighted_imbalance = np.sum(
                    imbalance_array * self.depth_weights[: len(depth_imbalances)]
                )
                return float(weighted_imbalance)

            return 0.0

        except Exception as e:
            logger.debug(f"Multi-layer depth imbalance calculation failed: {e}")
            return 0.0

    async def _calculate_volume_weighted_pressure(
        self, bids: List, asks: List
    ) -> float:
        """
        Volume-weighted pressure with distance from mid-price consideration

        Orders closer to mid-price have higher impact on price discovery
        """
        try:
            if not bids or not asks:
                return 0.0

            mid_price = (float(bids[0][0]) + float(asks[0][0])) / 2

            # Calculate pressure with distance weighting
            bid_pressure = 0.0
            ask_pressure = 0.0

            for bid in bids[:20]:
                price, volume = float(bid[0]), float(bid[1])
                distance = abs(price - mid_price)
                weight = np.exp(-distance / mid_price * 100)  # Distance decay
                bid_pressure += volume * weight

            for ask in asks[:20]:
                price, volume = float(ask[0]), float(ask[1])
                distance = abs(price - mid_price)
                weight = np.exp(-distance / mid_price * 100)  # Distance decay
                ask_pressure += volume * weight

            total_pressure = bid_pressure + ask_pressure
            if total_pressure > 0:
                return (bid_pressure - ask_pressure) / total_pressure

            return 0.0

        except Exception as e:
            logger.debug(f"Volume-weighted pressure calculation failed: {e}")
            return 0.0

    async def _calculate_spread_toxicity(self, bids: List, asks: List) -> float:
        """
        Calculate spread toxicity based on spread widening and order flow

        High toxicity indicates adverse selection risk
        """
        try:
            if not bids or not asks:
                return 0.0

            best_bid = float(bids[0][0])
            best_ask = float(asks[0][0])
            spread = best_ask - best_bid
            mid_price = (best_bid + best_ask) / 2

            # Spread in basis points
            spread_bps = (spread / mid_price) * 10000

            # Toxicity increases with spread width
            base_toxicity = min(1.0, spread_bps / 50)  # 50 bps = max toxicity

            # Adjust for order flow imbalance
            if len(self.ofi_history) > 0:
                recent_ofi = list(self.ofi_history)[-5:]
                ofi_volatility = np.std(recent_ofi) if len(recent_ofi) > 1 else 0
                flow_toxicity = min(1.0, ofi_volatility * 5)  # Volatile flow = toxic
                return (base_toxicity + flow_toxicity) / 2

            return base_toxicity

        except Exception as e:
            logger.debug(f"Spread toxicity calculation failed: {e}")
            return 0.0

    async def _calculate_volume_weighted_bias(self, bids: List, asks: List) -> float:
        """Calculate volume-weighted directional bias"""
        try:
            bid_vwap = self._calculate_vwap(bids[:10])
            ask_vwap = self._calculate_vwap(asks[:10])
            mid_price = (float(bids[0][0]) + float(asks[0][0])) / 2

            if bid_vwap > 0 and ask_vwap > 0:
                vwap_imbalance = (bid_vwap - ask_vwap) / mid_price
                return np.tanh(vwap_imbalance * 100)  # Normalize to [-1, 1]

            return 0.0

        except Exception:
            return 0.0

    def _calculate_vwap(self, orders: List) -> float:
        """Calculate Volume Weighted Average Price"""
        if not orders:
            return 0.0

        total_value = sum(float(price) * float(volume) for price, volume in orders)
        total_volume = sum(float(volume) for _, volume in orders)

        return total_value / total_volume if total_volume > 0 else 0.0

    async def _detect_institutional_pressure(self, bids: List, asks: List) -> float:
        """
        Detect institutional buying/selling pressure

        Institutional orders typically:
        - Have large size at multiple levels
        - Show consistent depth across levels
        - Create persistent pressure patterns
        """
        try:
            # Analyze order size patterns
            bid_sizes = [float(b[1]) for b in bids[:10]]
            ask_sizes = [float(a[1]) for a in asks[:10]]

            if len(bid_sizes) < 5 or len(ask_sizes) < 5:
                return 0.0

            # Institutional indicators
            bid_consistency = 1.0 - (np.std(bid_sizes) / (np.mean(bid_sizes) + 1e-8))
            ask_consistency = 1.0 - (np.std(ask_sizes) / (np.mean(ask_sizes) + 1e-8))

            # Large order presence
            avg_size = np.mean(bid_sizes + ask_sizes)
            large_ratio = sum(
                1 for s in bid_sizes + ask_sizes if s > avg_size * 2
            ) / len(bid_sizes + ask_sizes)

            # Depth persistence
            bid_depth_ratio = min(bid_sizes) / (max(bid_sizes) + 1e-8)
            ask_depth_ratio = min(ask_sizes) / (max(ask_sizes) + 1e-8)
            depth_persistence = (bid_depth_ratio + ask_depth_ratio) / 2

            # Combine indicators
            institutional_score = (
                bid_consistency * 0.3
                + ask_consistency * 0.3
                + large_ratio * 0.2
                + depth_persistence * 0.2
            )

            return max(0.0, institutional_score)

        except Exception:
            return 0.0

    async def _calculate_liquidity_absorption(self, bids: List, asks: List) -> float:
        """Calculate liquidity absorption rate"""
        try:
            if len(bids) < 3 or len(asks) < 3:
                return 0.0

            # Check for wall patterns
            bid_wall = float(bids[0][1]) / (float(bids[1][1]) + 1e-8)
            ask_wall = float(asks[0][1]) / (float(asks[1][1]) + 1e-8)

            # Absorption is high when there are strong walls
            absorption = max(bid_wall, ask_wall) / 10  # Normalize
            return min(1.0, absorption)

        except Exception:
            return 0.0

    async def _calculate_microstructure_signal(self, bids: List, asks: List) -> float:
        """Calculate microstructure-based signal"""
        try:
            # Combine multiple microstructure signals
            ofi_signal = await self._calculate_enhanced_ofi(bids, asks)
            depth_signal = await self._calculate_multi_layer_depth_imbalance(bids, asks)
            pressure_signal = await self._calculate_volume_weighted_pressure(bids, asks)

            # Weighted combination
            microstructure_signal = (
                ofi_signal * 0.4 + depth_signal * 0.4 + pressure_signal * 0.2
            )

            return np.tanh(microstructure_signal * 2)  # Normalize and amplify

        except Exception:
            return 0.0

    async def _calculate_pressure_components(
        self, bids: List, asks: List
    ) -> Tuple[float, float]:
        """Calculate individual buying and selling pressure components"""
        try:
            buying_pressure = sum(
                float(b[1]) * np.exp(-float(b[0]) / 1000) for b in bids[:10]
            )
            selling_pressure = sum(
                float(a[1]) * np.exp(-float(a[0]) / 1000) for a in asks[:10]
            )

            return buying_pressure, selling_pressure

        except Exception:
            return 0.0, 0.0

    async def _detect_wall_strength(
        self, bids: List, asks: List
    ) -> Tuple[float, float]:
        """Detect strength of bid/ask walls"""
        try:
            if len(bids) < 2 or len(asks) < 2:
                return 0.0, 0.0

            # Wall strength ratio to next level
            bid_wall = float(bids[0][1]) / (float(bids[1][1]) + 1e-8)
            ask_wall = float(asks[0][1]) / (float(asks[1][1]) + 1e-8)

            # Normalize to 0-1 scale
            bid_wall_strength = min(1.0, bid_wall / 5)
            ask_wall_strength = min(1.0, ask_wall / 5)

            return bid_wall_strength, ask_wall_strength

        except Exception:
            return 0.0, 0.0

    async def _calculate_signal_reliability(self, bias: DirectionalBias) -> float:
        """Calculate signal reliability based on consensus of indicators"""
        try:
            # Check agreement between different signals
            signals = [
                bias.ofi_score,
                bias.depth_imbalance,
                bias.pressure_imbalance,
                bias.microstructure_signal,
            ]

            if not signals:
                return 0.0

            # Calculate signal agreement (lower variance = higher reliability)
            signal_variance = np.var(signals)
            reliability = max(0.0, 1.0 - signal_variance * 2)

            # Boost reliability if institutional pressure is high
            if bias.institutional_pressure > 0.5:
                reliability = min(1.0, reliability * 1.2)

            return reliability

        except Exception:
            return 0.0

    async def _calculate_volatility_adjustment(self, bids: List, asks: List) -> float:
        """Calculate volatility-based signal adjustment"""
        try:
            if len(bids) < 10 or len(asks) < 10:
                return 1.0

            # Calculate price dispersion
            bid_prices = [float(b[0]) for b in bids[:10]]
            ask_prices = [float(a[0]) for a in asks[:10]]

            price_volatility = (np.std(bid_prices) + np.std(ask_prices)) / 2
            mid_price = (bid_prices[0] + ask_prices[0]) / 2

            relative_volatility = price_volatility / mid_price

            # Higher volatility = lower confidence in signals
            adjustment = max(0.5, 1.0 - relative_volatility * 10)
            return adjustment

        except Exception:
            return 1.0

    async def _calculate_execution_risk(
        self, bias: DirectionalBias, bids: List, asks: List
    ) -> float:
        """Calculate execution risk for following the signal"""
        try:
            # Risk factors
            spread_risk = bias.spread_toxicity
            liquidity_risk = 1.0 - bias.liquidity_absorption
            volatility_risk = 1.0 - bias.volatility_adjustment

            # Combined risk score
            execution_risk = (
                spread_risk * 0.4 + liquidity_risk * 0.3 + volatility_risk * 0.3
            )
            return min(1.0, execution_risk)

        except Exception:
            return 0.5

    async def _classify_directional_signal(self, bias: DirectionalBias) -> None:
        """Classify the directional signal based on composite metrics"""
        try:
            # Calculate composite signal strength
            composite_signal = (
                bias.ofi_score * 0.3
                + bias.depth_imbalance * 0.3
                + bias.pressure_imbalance * 0.2
                + bias.microstructure_signal * 0.2
            )

            # Apply volatility adjustment
            adjusted_signal = composite_signal * bias.volatility_adjustment

            # Classify direction
            if adjusted_signal > self.extreme_threshold:
                bias.direction_bias = SignalDirection.STRONG_BULLISH
            elif adjusted_signal > self.strong_threshold:
                bias.direction_bias = SignalDirection.BULLISH
            elif adjusted_signal < -self.extreme_threshold:
                bias.direction_bias = SignalDirection.STRONG_BEARISH
            elif adjusted_signal < -self.strong_threshold:
                bias.direction_bias = SignalDirection.BEARISH
            else:
                bias.direction_bias = SignalDirection.NEUTRAL

            # Classify strength
            signal_magnitude = abs(adjusted_signal)
            if signal_magnitude > self.extreme_threshold:
                bias.signal_strength = SignalStrength.EXTREME
            elif signal_magnitude > self.strong_threshold:
                bias.signal_strength = SignalStrength.STRONG
            elif signal_magnitude > self.moderate_threshold:
                bias.signal_strength = SignalStrength.MODERATE
            else:
                bias.signal_strength = SignalStrength.WEAK

        except Exception as e:
            logger.debug(f"Signal classification failed: {e}")
            bias.direction_bias = SignalDirection.NEUTRAL
            bias.signal_strength = SignalStrength.WEAK

    async def _calculate_confidence_level(self, bias: DirectionalBias) -> None:
        """Calculate confidence level for the signal"""
        try:
            # Base confidence from signal reliability
            base_confidence = bias.signal_reliability * 80

            # Boost from institutional pressure
            institutional_boost = bias.institutional_pressure * 15

            # Adjust for signal strength
            strength_multiplier = {
                SignalStrength.EXTREME: 1.2,
                SignalStrength.STRONG: 1.1,
                SignalStrength.MODERATE: 1.0,
                SignalStrength.WEAK: 0.8,
            }.get(bias.signal_strength, 1.0)

            # Penalty for execution risk
            risk_penalty = bias.execution_risk * 20

            # Final confidence
            bias.confidence_level = max(
                0.0,
                min(
                    100.0,
                    (base_confidence + institutional_boost) * strength_multiplier
                    - risk_penalty,
                ),
            )

            # Track high confidence signals
            if bias.confidence_level >= self.confidence_threshold:
                self.high_confidence_signals += 1

        except Exception:
            bias.confidence_level = 0.0

    async def _generate_trade_recommendations(self, bias: DirectionalBias) -> None:
        """Generate trade recommendations based on signal analysis"""
        try:
            if bias.confidence_level < self.confidence_threshold:
                bias.recommended_action = "hold"
                bias.entry_probability = 0.0
                return

            # Action based on direction and strength
            if bias.direction_bias in [
                SignalDirection.BULLISH,
                SignalDirection.STRONG_BULLISH,
            ]:
                bias.recommended_action = "long"
            elif bias.direction_bias in [
                SignalDirection.BEARISH,
                SignalDirection.STRONG_BEARISH,
            ]:
                bias.recommended_action = "short"
            else:
                bias.recommended_action = "hold"

            # Entry probability based on confidence and strength
            strength_multiplier = {
                SignalStrength.EXTREME: 1.0,
                SignalStrength.STRONG: 0.8,
                SignalStrength.MODERATE: 0.6,
                SignalStrength.WEAK: 0.3,
            }.get(bias.signal_strength, 0.0)

            bias.entry_probability = (bias.confidence_level / 100) * strength_multiplier

            # Risk management distances (based on volatility and spread)
            spread_pct = bias.spread_toxicity * 0.01  # Convert to percentage
            volatility_factor = (1.0 - bias.volatility_adjustment) * 0.02

            bias.stop_loss_distance = spread_pct + volatility_factor
            bias.take_profit_distance = (
                bias.stop_loss_distance * 2.5
            )  # 2.5:1 reward/risk

        except Exception:
            bias.recommended_action = "hold"
            bias.entry_probability = 0.0

    async def _update_adaptive_thresholds(self) -> None:
        """Update adaptive thresholds based on market conditions"""
        try:
            # Update every 5 minutes
            if (datetime.now() - self.last_adjustment).total_seconds() < 300:
                return

            if len(self.signal_history) < 20:
                return

            # Analyze recent signal performance
            recent_signals = list(self.signal_history)[-20:]
            avg_confidence = np.mean([s.confidence_level for s in recent_signals])

            # Adjust thresholds based on market conditions
            if avg_confidence < 50:  # Low confidence environment
                self.signal_threshold *= 1.1  # Make more selective
                self.market_regime = "volatile"
            elif avg_confidence > 80:  # High confidence environment
                self.signal_threshold *= 0.95  # Be more aggressive
                self.market_regime = "trending"
            else:
                self.market_regime = "normal"

            # Keep thresholds in reasonable bounds
            self.signal_threshold = max(0.05, min(0.3, self.signal_threshold))
            self.last_adjustment = datetime.now()

            logger.debug(f"Adaptive thresholds updated - regime: {self.market_regime}")

        except Exception as e:
            logger.debug(f"Adaptive threshold update failed: {e}")

    def _create_neutral_signal(self, symbol: str, reason: str) -> DirectionalBias:
        """Create neutral signal when analysis fails"""
        bias = DirectionalBias(
            symbol=symbol,
            direction_bias=SignalDirection.NEUTRAL,
            signal_strength=SignalStrength.WEAK,
            confidence_level=0.0,
            recommended_action="hold",
        )
        logger.debug(f"Neutral signal created for {symbol}: {reason}")
        return bias

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get generator performance metrics"""
        high_confidence_rate = (
            self.high_confidence_signals / max(1, self.total_signals_generated)
        ) * 100

        return {
            "total_signals_generated": self.total_signals_generated,
            "high_confidence_signals": self.high_confidence_signals,
            "high_confidence_rate": f"{high_confidence_rate:.1f}%",
            "current_threshold": round(self.signal_threshold, 3),
            "market_regime": self.market_regime,
            "signal_history_size": len(self.signal_history),
            "ofi_levels_analyzed": len(self.ofi_levels),
            "depth_levels_analyzed": len(self.depth_levels),
            "adaptive_adjustments": "enabled",
        }

    async def cleanup_old_signals(self, max_age_hours: int = 24) -> None:
        """Clean up old signals to maintain memory efficiency"""
        try:
            cutoff_time = datetime.now() - timedelta(hours=max_age_hours)

            self.signal_history = deque(
                (s for s in self.signal_history if s.timestamp > cutoff_time),
                maxlen=self.signal_history.maxlen,
            )

            logger.debug("Directional Bias Generator cleanup completed")

        except Exception as e:
            logger.error(f"Directional bias cleanup failed: {e}")


# Factory function
def create_directional_bias_generator(
    history_size: int = 500,
    signal_threshold: float = 0.12,
    confidence_threshold: float = 65.0,
) -> DirectionalBiasGenerator:
    """Create directional bias generator with optimal configuration"""
    return DirectionalBiasGenerator(
        history_size=history_size,
        signal_threshold=signal_threshold,
        confidence_threshold=confidence_threshold,
    )
