#!/usr/bin/env python3
"""
Market Regime Detector
======================

Detects market regimes using L3 trade intensity and microstructure patterns.
Provides real-time regime classification for adaptive trading strategies.
"""

import time
import numpy as np
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque
from enum import Enum

from ..strategies.advanced_l2_combo_scanner import L2ComboMetrics

logger = logging.getLogger(__name__)


class MarketRegime(Enum):
    """Market regime classifications"""

    BULL_VOLATILE = "bull_volatile"  # High intensity, positive flow
    BULL_STABLE = "bull_stable"  # Moderate intensity, positive flow
    SIDEWAYS_LOW = "sideways_low"  # Low intensity, balanced flow
    SIDEWAYS_CHOPPY = "sideways_choppy"  # High intensity, balanced flow
    BEAR_VOLATILE = "bear_volatile"  # High intensity, negative flow
    BEAR_STABLE = "bear_stable"  # Moderate intensity, negative flow
    LIQUIDITY_CRISIS = "liquidity_crisis"  # Extreme VPIN, low liquidity
    INSTITUTIONAL_ACCUMULATION = (
        "institutional_accumulation"  # High iceberg, steady flow
    )


@dataclass
class RegimeSignals:
    """Market regime detection signals"""

    current_regime: MarketRegime
    regime_confidence: float  # 0-1
    trade_intensity_zscore: float
    vpin_zscore: float
    flow_imbalance_zscore: float
    timing_regularity_zscore: float
    iceberg_confidence_zscore: float
    regime_duration_minutes: int
    regime_stability_score: float  # 0-1
    transition_probability: Dict[MarketRegime, float] = field(default_factory=dict)
    recommended_strategy_adjustments: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


@dataclass
class RegimeHistory:
    """Historical regime data for analysis"""

    regime_sequence: List[MarketRegime] = field(default_factory=list)
    regime_durations: Dict[MarketRegime, List[int]] = field(default_factory=dict)
    transition_matrix: Dict[Tuple[MarketRegime, MarketRegime], int] = field(
        default_factory=dict
    )
    regime_performance: Dict[MarketRegime, Dict[str, float]] = field(
        default_factory=dict
    )


class MarketRegimeDetector:
    """Advanced market regime detection using L3 microstructure signals"""

    def __init__(self, history_size: int = 1000, update_interval_seconds: int = 60):
        """
        Initialize market regime detector

        Args:
            history_size: Number of data points to keep in memory
            update_interval_seconds: Minimum seconds between regime updates
        """
        self.history_size = history_size
        self.update_interval = update_interval_seconds

        # Data storage
        self.l3_history: deque = deque(maxlen=history_size)
        self.regime_history: RegimeHistory = RegimeHistory()
        self.current_regime: Optional[MarketRegime] = None
        self.last_regime_update: float = 0

        # Statistical baselines (updated continuously)
        self.baseline_intensity = 1.0
        self.baseline_vpin = 0.5
        self.baseline_flow_imbalance = 0.0
        self.baseline_timing = 0.5
        self.baseline_iceberg = 0.3

        # Regime detection parameters
        self.INTENSITY_THRESHOLD_HIGH = 2.0  # 2x normal intensity
        self.INTENSITY_THRESHOLD_LOW = 0.3  # 30% of normal intensity
        self.VPIN_THRESHOLD_CRISIS = 0.8  # High informed trading
        self.FLOW_IMBALANCE_THRESHOLD = 0.3  # Strong directional bias
        self.TIMING_REGULARITY_THRESHOLD = 0.7  # Regular trade arrivals
        self.ICEBERG_THRESHOLD_INSTITUTIONAL = 0.6  # Strong hidden liquidity

    def update_regime(
        self, l3_metrics: L2ComboMetrics, force_update: bool = False
    ) -> RegimeSignals:
        """
        Update market regime based on current L3 metrics

        Args:
            l3_metrics: Current L2ComboMetrics with L3 analysis
            force_update: Force regime update regardless of timing

        Returns:
            RegimeSignals with current regime analysis
        """
        try:
            current_time = time.time()

            # Check update interval
            if (
                not force_update
                and (current_time - self.last_regime_update) < self.update_interval
            ):
                return self._get_current_regime_signals()

            # Add to history
            self.l3_history.append(l3_metrics)
            self._update_baselines()

            # Calculate z-scores
            intensity_z = self._calculate_zscore(
                getattr(l3_metrics, "trade_intensity", 1.0), self.baseline_intensity
            )
            vpin_z = self._calculate_zscore(
                getattr(l3_metrics, "vpin_score", 0.5), self.baseline_vpin
            )
            flow_z = self._calculate_zscore(
                getattr(l3_metrics, "trade_flow_imbalance", 0.0),
                self.baseline_flow_imbalance,
            )
            timing_z = self._calculate_zscore(
                getattr(l3_metrics, "microstructure_timing_score", 0.5),
                self.baseline_timing,
            )
            iceberg_z = self._calculate_zscore(
                getattr(l3_metrics, "iceberg_confidence", 0.3), self.baseline_iceberg
            )

            # Detect regime
            new_regime = self._detect_regime(
                intensity_z, vpin_z, flow_z, timing_z, iceberg_z
            )
            regime_confidence = self._calculate_regime_confidence(
                intensity_z, vpin_z, flow_z, timing_z, iceberg_z, new_regime
            )

            # Update regime tracking
            if new_regime != self.current_regime:
                self._handle_regime_transition(self.current_regime, new_regime)
                self.current_regime = new_regime
                self.last_regime_update = current_time

                logger.info(
                    f"🔄 REGIME CHANGE: {self.current_regime} → {new_regime} "
                    f"(confidence: {regime_confidence:.3f})"
                )

            # Calculate regime duration and stability
            regime_duration = self._calculate_regime_duration()
            regime_stability = self._calculate_regime_stability()

            # Get transition probabilities
            transition_probs = self._calculate_transition_probabilities()

            # Generate strategy recommendations
            recommendations = self._generate_strategy_recommendations(
                new_regime, regime_confidence
            )

            # Create regime signals
            signals = RegimeSignals(
                current_regime=new_regime,
                regime_confidence=regime_confidence,
                trade_intensity_zscore=intensity_z,
                vpin_zscore=vpin_z,
                flow_imbalance_zscore=flow_z,
                timing_regularity_zscore=timing_z,
                iceberg_confidence_zscore=iceberg_z,
                regime_duration_minutes=regime_duration,
                regime_stability_score=regime_stability,
                transition_probability=transition_probs,
                recommended_strategy_adjustments=recommendations,
                timestamp=current_time,
            )

            return signals

        except Exception as e:
            logger.error(f"❌ Regime update failed: {e}")
            return self._get_fallback_regime_signals()

    def _detect_regime(
        self,
        intensity_z: float,
        vpin_z: float,
        flow_z: float,
        timing_z: float,
        iceberg_z: float,
    ) -> MarketRegime:
        """Detect market regime based on z-score patterns"""

        # Check for crisis conditions first
        if vpin_z > 2.0 and intensity_z > 1.5:
            return MarketRegime.LIQUIDITY_CRISIS

        # Check for institutional accumulation
        if iceberg_z > 1.5 and timing_z > 0.5 and abs(flow_z) < 1.0:
            return MarketRegime.INSTITUTIONAL_ACCUMULATION

        # Determine market direction from flow imbalance
        if flow_z > self.FLOW_IMBALANCE_THRESHOLD:
            # Bullish regimes
            if intensity_z > self.INTENSITY_THRESHOLD_HIGH:
                return MarketRegime.BULL_VOLATILE
            elif intensity_z > self.INTENSITY_THRESHOLD_LOW:
                return MarketRegime.BULL_STABLE
            else:
                return MarketRegime.SIDEWAYS_LOW

        elif flow_z < -self.FLOW_IMBALANCE_THRESHOLD:
            # Bearish regimes
            if intensity_z > self.INTENSITY_THRESHOLD_HIGH:
                return MarketRegime.BEAR_VOLATILE
            elif intensity_z > self.INTENSITY_THRESHOLD_LOW:
                return MarketRegime.BEAR_STABLE
            else:
                return MarketRegime.SIDEWAYS_LOW

        else:
            # Sideways regimes
            if intensity_z > self.INTENSITY_THRESHOLD_HIGH:
                return MarketRegime.SIDEWAYS_CHOPPY
            else:
                return MarketRegime.SIDEWAYS_LOW

    def _calculate_regime_confidence(
        self,
        intensity_z: float,
        vpin_z: float,
        flow_z: float,
        timing_z: float,
        iceberg_z: float,
        regime: MarketRegime,
    ) -> float:
        """Calculate confidence in regime detection (0-1)"""
        try:
            # Base confidence from signal strength
            signal_strengths = [
                min(abs(intensity_z) / 2.0, 1.0),  # Normalize to 0-1
                min(abs(vpin_z) / 2.0, 1.0),
                min(abs(flow_z) / 1.0, 1.0),
                min(abs(timing_z) / 1.5, 1.0),
                min(abs(iceberg_z) / 2.0, 1.0),
            ]

            base_confidence = np.mean(signal_strengths)

            # Regime-specific confidence adjustments
            if regime == MarketRegime.LIQUIDITY_CRISIS:
                # High confidence when VPIN and intensity are both high
                crisis_confidence = min((vpin_z + intensity_z) / 4.0, 1.0)
                base_confidence = max(base_confidence, crisis_confidence)

            elif regime == MarketRegime.INSTITUTIONAL_ACCUMULATION:
                # High confidence when iceberg and timing are strong
                inst_confidence = min((iceberg_z + timing_z) / 3.0, 1.0)
                base_confidence = max(base_confidence, inst_confidence)

            # Historical consistency adjustment
            if len(self.regime_history.regime_sequence) >= 10:
                recent_regimes = self.regime_history.regime_sequence[-10:]
                consistency = sum(1 for r in recent_regimes if r == regime) / len(
                    recent_regimes
                )
                base_confidence = base_confidence * (0.5 + 0.5 * consistency)

            return max(0.1, min(1.0, base_confidence))

        except Exception as e:
            logger.error(f"❌ Regime confidence calculation failed: {e}")
            return 0.5

    def _update_baselines(self):
        """Update statistical baselines using exponential moving average"""
        if len(self.l3_history) < 10:
            return

        # Get recent metrics
        recent_metrics = list(self.l3_history)[-50:]

        # Update baselines with EMA
        alpha = 0.1  # Smoothing factor

        recent_intensity = np.mean(
            [getattr(m, "trade_intensity", 1.0) for m in recent_metrics]
        )
        recent_vpin = np.mean([getattr(m, "vpin_score", 0.5) for m in recent_metrics])
        recent_flow = np.mean(
            [getattr(m, "trade_flow_imbalance", 0.0) for m in recent_metrics]
        )
        recent_timing = np.mean(
            [getattr(m, "microstructure_timing_score", 0.5) for m in recent_metrics]
        )
        recent_iceberg = np.mean(
            [getattr(m, "iceberg_confidence", 0.3) for m in recent_metrics]
        )

        self.baseline_intensity = (
            alpha * recent_intensity + (1 - alpha) * self.baseline_intensity
        )
        self.baseline_vpin = alpha * recent_vpin + (1 - alpha) * self.baseline_vpin
        self.baseline_flow_imbalance = (
            alpha * recent_flow + (1 - alpha) * self.baseline_flow_imbalance
        )
        self.baseline_timing = (
            alpha * recent_timing + (1 - alpha) * self.baseline_timing
        )
        self.baseline_iceberg = (
            alpha * recent_iceberg + (1 - alpha) * self.baseline_iceberg
        )

    def _calculate_zscore(self, value: float, baseline: float) -> float:
        """Calculate z-score for value relative to baseline"""
        if baseline <= 0:
            return 0.0

        # Use simple z-score with assumed standard deviation
        std_dev = baseline * 0.5  # Assume 50% coefficient of variation
        if std_dev == 0:
            return 0.0

        return (value - baseline) / std_dev

    def _handle_regime_transition(
        self, old_regime: Optional[MarketRegime], new_regime: MarketRegime
    ):
        """Handle regime transition and update history"""
        if old_regime:
            # Record transition
            transition_key = (old_regime, new_regime)
            self.regime_history.transition_matrix[transition_key] = (
                self.regime_history.transition_matrix.get(transition_key, 0) + 1
            )

            # Record duration of old regime
            if old_regime not in self.regime_history.regime_durations:
                self.regime_history.regime_durations[old_regime] = []

            duration = int(
                (time.time() - self.last_regime_update) / 60
            )  # Convert to minutes
            self.regime_history.regime_durations[old_regime].append(duration)

        # Add to sequence
        self.regime_history.regime_sequence.append(new_regime)

        # Keep sequence size manageable
        if len(self.regime_history.regime_sequence) > self.history_size:
            self.regime_history.regime_sequence = self.regime_history.regime_sequence[
                -self.history_size :
            ]

    def _calculate_regime_duration(self) -> int:
        """Calculate duration of current regime in minutes"""
        if not self.last_regime_update:
            return 0

        return int((time.time() - self.last_regime_update) / 60)

    def _calculate_regime_stability(self) -> float:
        """Calculate stability of current regime (0-1)"""
        if len(self.regime_history.regime_sequence) < 10:
            return 0.5

        # Check how consistent recent regime has been
        recent_regimes = self.regime_history.regime_sequence[-20:]
        if not recent_regimes:
            return 0.5

        current_count = sum(1 for r in recent_regimes if r == self.current_regime)
        stability = current_count / len(recent_regimes)

        return stability

    def _calculate_transition_probabilities(self) -> Dict[MarketRegime, float]:
        """Calculate probability of transitioning to other regimes"""
        if not self.current_regime:
            return {}

        # Get historical transitions from current regime
        transitions_from_current = {}
        total_transitions = 0

        for (
            from_regime,
            to_regime,
        ), count in self.regime_history.transition_matrix.items():
            if from_regime == self.current_regime:
                transitions_from_current[to_regime] = count
                total_transitions += count

        # Calculate probabilities
        probabilities = {}
        if total_transitions > 0:
            for regime, count in transitions_from_current.items():
                probabilities[regime] = count / total_transitions

        return probabilities

    def _generate_strategy_recommendations(
        self, regime: MarketRegime, confidence: float
    ) -> List[str]:
        """Generate strategy recommendations based on regime"""
        recommendations = []

        if confidence < 0.5:
            recommendations.append("⚠️ Low regime confidence - reduce position sizes")

        if regime == MarketRegime.BULL_VOLATILE:
            recommendations.extend(
                [
                    "🚀 Use momentum strategies with tight stops",
                    "📈 Consider breakout trading with volatility filters",
                    "⚡ Reduce position size due to high volatility",
                ]
            )
        elif regime == MarketRegime.BULL_STABLE:
            recommendations.extend(
                [
                    "📈 Use trend-following strategies",
                    "🎯 Consider pyramid position building",
                    "✅ Normal position sizes appropriate",
                ]
            )
        elif regime == MarketRegime.SIDEWAYS_LOW:
            recommendations.extend(
                [
                    "🔄 Use mean reversion strategies",
                    "📊 Consider range-bound trading",
                    "⏰ Be patient with trade entries",
                ]
            )
        elif regime == MarketRegime.SIDEWAYS_CHOPPY:
            recommendations.extend(
                [
                    "⚠️ Reduce trading frequency",
                    "🛡️ Use wider stops to avoid noise",
                    "💰 Consider preserving capital",
                ]
            )
        elif regime == MarketRegime.BEAR_VOLATILE:
            recommendations.extend(
                [
                    "📉 Use short-selling strategies with tight risk",
                    "⚡ Consider fast scalping approaches",
                    "🛑 Reduce exposure significantly",
                ]
            )
        elif regime == MarketRegime.BEAR_STABLE:
            recommendations.extend(
                [
                    "📉 Use trend-following short strategies",
                    "🎯 Consider systematic position building",
                    "✅ Moderate position sizes",
                ]
            )
        elif regime == MarketRegime.LIQUIDITY_CRISIS:
            recommendations.extend(
                [
                    "🚨 EMERGENCY: Reduce all positions immediately",
                    "💰 Preserve capital above all else",
                    "⏸️ Consider pausing trading until stability returns",
                ]
            )
        elif regime == MarketRegime.INSTITUTIONAL_ACCUMULATION:
            recommendations.extend(
                [
                    "🏦 Follow institutional flow direction",
                    "📈 Use position building strategies",
                    "⏰ Be patient for larger moves",
                ]
            )

        return recommendations

    def _get_current_regime_signals(self) -> RegimeSignals:
        """Get current regime signals without updating"""
        if not self.current_regime:
            return self._get_fallback_regime_signals()

        return RegimeSignals(
            current_regime=self.current_regime,
            regime_confidence=0.8,
            trade_intensity_zscore=0.0,
            vpin_zscore=0.0,
            flow_imbalance_zscore=0.0,
            timing_regularity_zscore=0.0,
            iceberg_confidence_zscore=0.0,
            regime_duration_minutes=self._calculate_regime_duration(),
            regime_stability_score=self._calculate_regime_stability(),
            transition_probability=self._calculate_transition_probabilities(),
            recommended_strategy_adjustments=self._generate_strategy_recommendations(
                self.current_regime, 0.8
            ),
        )

    def _get_fallback_regime_signals(self) -> RegimeSignals:
        """Get fallback regime signals when detection fails"""
        return RegimeSignals(
            current_regime=MarketRegime.SIDEWAYS_LOW,
            regime_confidence=0.3,
            trade_intensity_zscore=0.0,
            vpin_zscore=0.0,
            flow_imbalance_zscore=0.0,
            timing_regularity_zscore=0.0,
            iceberg_confidence_zscore=0.0,
            regime_duration_minutes=0,
            regime_stability_score=0.3,
            transition_probability={},
            recommended_strategy_adjustments=[
                "⚠️ Regime detection unavailable - use conservative approach"
            ],
        )

    def get_regime_statistics(self) -> Dict[str, Any]:
        """Get comprehensive regime statistics"""
        try:
            stats = {
                "current_regime": (
                    self.current_regime.value if self.current_regime else "unknown"
                ),
                "total_regime_changes": len(self.regime_history.regime_sequence),
                "unique_regimes_observed": len(
                    set(self.regime_history.regime_sequence)
                ),
                "average_regime_duration_minutes": 0,
                "most_frequent_regime": "unknown",
                "regime_distribution": {},
                "transition_matrix_summary": {},
            }

            if self.regime_history.regime_durations:
                all_durations = []
                for durations in self.regime_history.regime_durations.values():
                    all_durations.extend(durations)

                if all_durations:
                    stats["average_regime_duration_minutes"] = np.mean(all_durations)

            # Most frequent regime
            if self.regime_history.regime_sequence:
                regime_counts = {}
                for regime in self.regime_history.regime_sequence:
                    regime_counts[regime.value] = regime_counts.get(regime.value, 0) + 1

                if regime_counts:
                    stats["most_frequent_regime"] = max(
                        regime_counts, key=regime_counts.get
                    )
                    stats["regime_distribution"] = regime_counts

            # Transition matrix summary
            for (
                from_regime,
                to_regime,
            ), count in self.regime_history.transition_matrix.items():
                key = f"{from_regime.value} → {to_regime.value}"
                stats["transition_matrix_summary"][key] = count

            return stats

        except Exception as e:
            logger.error(f"❌ Regime statistics calculation failed: {e}")
            return {"error": "Failed to calculate statistics"}

    def should_pause_trading(self) -> Tuple[bool, str]:
        """
        Determine if trading should be paused based on current regime

        Returns:
            Tuple of (should_pause, reason)
        """
        if not self.current_regime:
            return False, "no_regime_data"

        if self.current_regime == MarketRegime.LIQUIDITY_CRISIS:
            return True, "liquidity_crisis_detected"

        if self.current_regime == MarketRegime.SIDEWAYS_CHOPPY:
            return True, "choppy_market_conditions"

        # Check for rapid regime changes (instability)
        recent_changes = (
            len(self.regime_history.regime_sequence[-10:])
            if len(self.regime_history.regime_sequence) >= 10
            else 0
        )
        if recent_changes > 5:  # More than 5 regime changes in recent history
            return True, "excessive_regime_instability"

        return False, "normal_conditions"
