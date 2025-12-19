#!/usr/bin/env python3
"""
Institutional Scoring V2 - Enhanced with Regime Detection and Cascade Protection

Advanced institutional scoring system incorporating:
- Regime-dependent weights (bull/bear/sideways)
- Cascade protection for liquidation events
- 10 institutional factors with proper weighting
- L2 volatility scoring with microstructure analysis
- Confidence-based signal aggregation

Author: FATDOG Institutional Trading System
Date: December 2025
"""

import numpy as np
from typing import Dict, Tuple, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class InstitutionalSignals:
    """Fixed: proper typing for all signals"""

    liquidation_cascade_strength: float  # 0-1
    oi_momentum_percent: float  # -100 to 100
    funding_acceleration: float  # raw value
    flow_persistence: float  # 0-1
    iceberg_detected: bool
    vpin_score: float  # 0-100
    order_book_imbalance: float  # -1 to 1
    basis_divergence: float  # percentage points
    dark_pool_ratio: float  # 0-1
    realized_vs_spot_gap: float  # percentage


@dataclass
class L2Volatility:
    """Fixed: separation of concerns"""

    spread_volatility: float  # std dev of spreads
    depth_volatility: float  # volatility of order depth
    wall_presence: bool
    wall_strength: float  # 0-1


class InstitutionalScoringV2:
    """Enhanced scoring with proper weighting and regime detection"""

    def __init__(self, config: Dict = None):
        self.config = config or {}

        # Regime-dependent weights (bull/bear/sideways)
        self.weights = {
            "bull": {
                "liquidation": 1.8,  # BUG FIX: was 5.0 (overweighted)
                "oi_momentum": 2.2,  # BUG FIX: was 2.0 (too low impact)
                "funding": 1.2,  # BUG FIX: was 1.5 (too volatile)
                "flow": 2.5,  # BUG FIX: was 3.0 (capped at 2.5)
                "iceberg": 8.0,  # BUG FIX: was 5.0 (too weak signal)
                "vpin": 1.5,  # NEW: VPIN weighting
                "obir": 2.0,  # NEW: Order book imbalance
                "basis": 1.3,  # NEW: Futures-spot basis
                "dark_pool": 1.8,  # NEW: Dark pool absorption
                "realized_gap": 2.2,  # NEW: Realized price signal
            },
            "bear": {
                "liquidation": 2.5,  # Higher weight in bear
                "oi_momentum": 1.8,
                "funding": 1.0,
                "flow": 2.0,
                "iceberg": 6.0,
                "vpin": 2.0,
                "obir": 1.5,
                "basis": 1.8,
                "dark_pool": 2.2,
                "realized_gap": 1.8,
            },
            "sideways": {
                "liquidation": 1.2,  # Lower weight, noise-prone
                "oi_momentum": 1.5,
                "funding": 0.8,
                "flow": 1.8,
                "iceberg": 5.0,
                "vpin": 1.2,
                "obir": 2.5,  # Higher in sideways (range traders)
                "basis": 1.0,
                "dark_pool": 1.5,
                "realized_gap": 1.2,
            },
        }

        # Allow config override for weights
        if "weights" in self.config:
            for regime, weights in self.config["weights"].items():
                if regime in self.weights:
                    self.weights[regime].update(weights)

        # Performance tracking
        self.total_scores = 0
        self.cascade_blocks = 0

        logger.info(
            "InstitutionalScoringV2 initialized with regime detection and cascade protection"
        )

    def detect_regime(self, volatility: float, momentum: float) -> str:
        """BUG FIX: Added regime detection (was missing)"""
        if abs(momentum) > 5 and volatility > 8:
            return "bull" if momentum > 0 else "bear"
        return "sideways"

    def score_institutional_signals(
        self,
        signals: InstitutionalSignals,
        volatility: float,
        momentum: float,
        regime: str = None,
    ) -> Tuple[float, Dict]:
        """Enhanced scoring with cascade protection and regime awareness"""

        self.total_scores += 1

        if regime is None:
            regime = self.detect_regime(volatility, momentum)

        w = self.weights[regime]
        breakdown = {}

        # CRITICAL: Cascade detection blocks trades entirely
        if signals.liquidation_cascade_strength > 0.75:
            self.cascade_blocks += 1
            logger.warning(
                f"LIQUIDATION_CASCADE_DETECTED: strength={signals.liquidation_cascade_strength:.3f}"
            )
            return 0.0, {
                "error": "LIQUIDATION_CASCADE_DETECTED",
                "cascade_strength": signals.liquidation_cascade_strength,
            }

        # Liquidation score (0-10 range)
        liq_score = signals.liquidation_cascade_strength**1.3 * 10 * w["liquidation"]
        breakdown["liquidation"] = liq_score

        # OI Momentum (capped to prevent outliers)
        oi_score = np.clip(signals.oi_momentum_percent / 20, -5, 15) * w["oi_momentum"]
        breakdown["oi_momentum"] = oi_score

        # Funding acceleration (normalized to prevent explosion)
        funding_score = np.tanh(signals.funding_acceleration * 5000) * 8 * w["funding"]
        breakdown["funding_accel"] = funding_score

        # Flow persistence (0-10 range)
        flow_score = signals.flow_persistence**0.8 * 10 * w["flow"]
        breakdown["flow_persistence"] = flow_score

        # Iceberg bonus (discrete signal)
        iceberg_score = 12.0 * w["iceberg"] if signals.iceberg_detected else 0
        breakdown["iceberg"] = iceberg_score

        # VPIN score (new - 0-15 range)
        vpin_score = signals.vpin_score / 100 * 15 * w["vpin"]
        breakdown["vpin"] = vpin_score

        # Order book imbalance (new - -10 to 10 range)
        obir_score = np.clip(signals.order_book_imbalance * 10, -10, 10) * w["obir"]
        breakdown["obir"] = obir_score

        # Basis divergence (new - -5 to 15 range)
        # Positive basis (contango) = bullish institutional longs
        basis_score = np.clip(signals.basis_divergence * 0.5, -5, 15) * w["basis"]
        breakdown["basis"] = basis_score

        # Dark pool ratio (new - 0-12 range)
        # Higher dark pool % = institutional activity
        dark_pool_score = signals.dark_pool_ratio * 12 * w["dark_pool"]
        breakdown["dark_pool"] = dark_pool_score

        # Realized vs spot gap (new - 0-10 range)
        # Negative gap (realized < spot) = underwater whales = bullish
        realized_score = (
            max(0, -signals.realized_vs_spot_gap * 0.1) * 10 * w["realized_gap"]
        )
        breakdown["realized_gap"] = realized_score

        institutional_total = sum(breakdown.values())
        breakdown["total"] = institutional_total
        breakdown["regime"] = regime

        return institutional_total, breakdown

    def score_l2_volatility(
        self, l2: L2Volatility, spread_baseline: float = 0.1
    ) -> Tuple[float, Dict]:
        """BUG FIX: Proper L2 volatility scoring with regime awareness"""
        breakdown = {}

        # Spread volatility (relative to baseline)
        spread_score = max(0, (l2.spread_volatility / spread_baseline - 1) * 5)
        breakdown["spread_vol"] = spread_score

        # Depth volatility (rapid order book changes = institutional activity)
        depth_score = l2.depth_volatility * 6
        breakdown["depth_vol"] = depth_score

        # Wall detection (discrete signal)
        wall_score = l2.wall_strength * 10 if l2.wall_presence else 0
        breakdown["wall_strength"] = wall_score

        l2_total = sum(breakdown.values())
        breakdown["total"] = l2_total

        return l2_total, breakdown

    def calculate_final_score(
        self,
        base_score: float,
        institutional_bonus: float,
        l2_bonus: float,
        confidence_multiplier: float = 1.0,
    ) -> Dict:
        """BUG FIX: Proper score aggregation with confidence weighting"""

        # Confidence multiplier reflects agreement across signals
        # 1.0 = signals agree, <1.0 = conflicting signals
        enhanced_score = (
            base_score + institutional_bonus + l2_bonus
        ) * confidence_multiplier

        # Signal strength categorization (fixed)
        if institutional_bonus >= 80:
            signal_strength = "STRONG"
            confidence_boost = 1.25
        elif institutional_bonus >= 40:
            signal_strength = "MODERATE"
            confidence_boost = 1.1
        elif institutional_bonus >= 20:
            signal_strength = "WEAK"
            confidence_boost = 0.85
        else:
            signal_strength = "NOISE"
            confidence_boost = 0.5

        return {
            "final_score": enhanced_score,
            "base_score": base_score,
            "institutional_bonus": institutional_bonus,
            "l2_bonus": l2_bonus,
            "signal_strength": signal_strength,
            "confidence_boost": confidence_boost,
            "adjusted_score": enhanced_score * confidence_boost,
            "recommendation": (
                "TRADE"
                if enhanced_score > 70
                else "MONITOR" if enhanced_score > 40 else "SKIP"
            ),
        }

    def get_performance_stats(self) -> Dict:
        """Get performance statistics for monitoring"""
        return {
            "total_scores": self.total_scores,
            "cascade_blocks": self.cascade_blocks,
            "cascade_block_rate": self.cascade_blocks / max(1, self.total_scores) * 100,
        }
