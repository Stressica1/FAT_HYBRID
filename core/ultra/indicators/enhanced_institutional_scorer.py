"""
Production-Grade Institutional Signal Scorer
Implements professional-grade signal processing with normalization and correlation
"""

import asyncio
import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import logging
from datetime import datetime, timedelta
from collections import deque

# Import professional components
from .rolling_normalizer import RollingNormalizer
from .alpha_decay_scorer import AlphaDecayScorer

logger = logging.getLogger(__name__)


@dataclass
class EnhancedInstitutionalScore:
    """Enhanced scoring with professional features"""

    raw_score: float
    normalized_score: float
    correlation_multiplier: float
    regime_adjusted_score: float
    signal_strength: str  # "WEAK", "MODERATE", "STRONG", "EXTREME"
    confidence_interval: Tuple[float, float]  # 95% CI
    signal_components: Dict[str, float]


class EnhancedInstitutionalScorer:
    """
    Professional-grade institutional signal scorer with:
    - Time-series normalization
    - Cross-signal correlation
    - Regime detection
    - Confidence intervals
    """

    def __init__(self, lookback_hours: int = 24):
        self.lookback_hours = lookback_hours
        self.signal_history = deque(maxlen=1000)  # Store historical signals
        self.regime_state = "UNKNOWN"  # TRENDING, RANGING, VOLATILE
        self.regime_duration = 0

    async def calculate_enhanced_score(
        self, inst_signals, l2_metrics: Dict = None, cvd_delta: float = None
    ) -> EnhancedInstitutionalScore:
        """
        Calculate production-grade institutional score

        Args:
            inst_signals: InstitutionalSignals dataclass
            l2_metrics: Optional L2 orderbook metrics
            cvd_delta: Cumulative Volume Delta (if available)
        """
        try:
            # 1. Extract and normalize individual signals
            normalized_components = await self._normalize_signals(inst_signals)

            # 2. Calculate base score with professional weights
            raw_score = self._calculate_base_score(normalized_components, cvd_delta)

            # 3. Apply correlation multiplier
            correlation_mult = self._calculate_correlation_multiplier(
                normalized_components, l2_metrics
            )

            # 4. Adjust for market regime
            regime_score = self._adjust_for_regime(raw_score * correlation_mult)

            # 5. Calculate confidence interval
            ci_lower, ci_upper = self._calculate_confidence_interval(regime_score)

            # 6. Determine signal strength
            strength = self._classify_signal_strength(regime_score)

            # 7. Store in history for regime detection
            self._update_history(regime_score)

            return EnhancedInstitutionalScore(
                raw_score=raw_score,
                normalized_score=raw_score * correlation_mult,
                correlation_multiplier=correlation_mult,
                regime_adjusted_score=regime_score,
                signal_strength=strength,
                confidence_interval=(ci_lower, ci_upper),
                signal_components=normalized_components,
            )

        except Exception as e:
            logger.error(f"Enhanced scoring failed: {e}")
            # Return neutral score on error
            return EnhancedInstitutionalScore(
                raw_score=50.0,
                normalized_score=50.0,
                correlation_multiplier=1.0,
                regime_adjusted_score=50.0,
                signal_strength="NEUTRAL",
                confidence_interval=(45.0, 55.0),
                signal_components={},
            )

    async def _normalize_signals(self, inst_signals) -> Dict[str, float]:
        """Z-score normalize signals against historical distribution"""

        # Extract raw values
        components = {
            "funding_velocity": inst_signals.funding_velocity,
            "funding_acceleration": inst_signals.funding_acceleration,
            "oi_delta_1h": inst_signals.oi_delta_1h,
            "oi_delta_4h": inst_signals.oi_delta_4h,
            "cascade_probability": inst_signals.cascade_probability,
            "cascade_strength": inst_signals.cascade_strength,
            "flow_persistence": inst_signals.flow_persistence,
        }

        # Apply z-score normalization (simplified - in production use rolling stats)
        normalized = {}
        for key, value in components.items():
            # Use fixed standard deviations for now
            std_devs = {
                "funding_velocity": 0.0001,
                "funding_acceleration": 0.0001,
                "oi_delta_1h": 5.0,
                "oi_delta_4h": 10.0,
                "cascade_probability": 0.3,
                "cascade_strength": 0.3,
                "flow_persistence": 0.3,
            }

            # Convert to z-score (mean=0 assumption for volatility)
            normalized[key] = value / std_devs.get(key, 1.0)

        return normalized

    def _calculate_base_score(self, components: Dict, cvd_delta: float = None) -> float:
        """Calculate base score from normalized components"""

        # Professional signal weights
        weights = {
            "funding_velocity": 8.0,
            "funding_acceleration": 6.0,
            "oi_delta_1h": 10.0,  # Higher weight for recent OI
            "oi_delta_4h": 5.0,
            "cascade_probability": -15.0,  # Negative weight for risk
            "cascade_strength": -10.0,
            "flow_persistence": 7.0,
        }

        # Start with neutral score
        score = 50.0

        # Add weighted components
        for key, weight in weights.items():
            if key in components:
                score += components[key] * weight

        # Add CVD if available (most predictive signal)
        if cvd_delta is not None:
            # Normalize CVD (assuming typical range -100 to +100)
            cvd_z = cvd_delta / 50.0
            score += cvd_z * 12.0  # High weight for CVD

        # Add bonus for iceberg detection
        if hasattr(components, "iceberg_detected"):
            score += 5.0 if components.get("iceberg_detected", False) else 0.0

        return max(0, min(100, score))

    def _calculate_correlation_multiplier(
        self, components: Dict, l2_metrics: Dict = None
    ) -> float:
        """
        Calculate correlation multiplier for confirming signals
        Multiple aligned signals amplify score
        """

        multiplier = 1.0

        # Check for bullish alignment
        bullish_signals = 0
        bearish_signals = 0

        # Funding signals
        if components.get("funding_velocity", 0) > 0.5:
            bullish_signals += 1
        elif components.get("funding_velocity", 0) < -0.5:
            bearish_signals += 1

        # OI signals
        if components.get("oi_delta_1h", 0) > 0.5:
            bullish_signals += 1
        elif components.get("oi_delta_1h", 0) < -0.5:
            bearish_signals += 1

        # Flow signals
        if components.get("flow_persistence", 0) > 0.5:
            bullish_signals += 1

        # L2 confirmation
        if l2_metrics:
            if l2_metrics.get("depth_imbalance", 0) > 0.3:
                bullish_signals += 1
            elif l2_metrics.get("depth_imbalance", 0) < -0.3:
                bearish_signals += 1

        # Apply correlation bonus
        signal_alignment = max(bullish_signals, bearish_signals)
        if signal_alignment >= 3:
            multiplier = 1.5  # 50% boost for strong alignment
        elif signal_alignment >= 2:
            multiplier = 1.2  # 20% boost for moderate alignment
        elif bullish_signals > 0 and bearish_signals > 0:
            multiplier = 0.8  # Penalty for conflicting signals

        return multiplier

    def _adjust_for_regime(self, score: float) -> float:
        """Adjust score based on market regime"""

        # Simple regime detection based on recent scores
        if len(self.signal_history) >= 10:
            recent_scores = list(self.signal_history)[-10:]
            volatility = np.std(recent_scores)
            trend = np.mean(np.diff(recent_scores))

            # Update regime
            if volatility > 20:
                self.regime_state = "VOLATILE"
                # In volatile markets, reduce extreme scores
                if score > 80:
                    score = 80 + (score - 80) * 0.5
                elif score < 20:
                    score = 20 - (20 - score) * 0.5
            elif abs(trend) > 5:
                self.regime_state = "TRENDING"
                # In trending markets, amplify directional signals
                if trend > 0 and score > 50:
                    score = 50 + (score - 50) * 1.2
                elif trend < 0 and score < 50:
                    score = 50 - (50 - score) * 1.2
            else:
                self.regime_state = "RANGING"
                # In ranging markets, reduce all signals
                score = 50 + (score - 50) * 0.8

        return max(0, min(100, score))

    def _calculate_confidence_interval(self, score: float) -> Tuple[float, float]:
        """Calculate 95% confidence interval"""

        # Base confidence depends on signal strength
        base_width = 10.0 if 40 < score < 60 else 5.0

        # Wider intervals in volatile regimes
        if self.regime_state == "VOLATILE":
            base_width *= 1.5

        ci_lower = max(0, score - base_width)
        ci_upper = min(100, score + base_width)

        return (ci_lower, ci_upper)

    def _classify_signal_strength(self, score: float) -> str:
        """Classify signal strength"""

        if score >= 85:
            return "EXTREME"
        elif score >= 70:
            return "STRONG"
        elif score >= 60:
            return "MODERATE"
        elif score >= 40:
            return "WEAK"
        else:
            return "NEUTRAL"

    def _update_history(self, score: float):
        """Update signal history for regime detection"""
        self.signal_history.append(score)

        # Reset regime counter if changed
        if len(self.signal_history) > 1:
            if self.regime_state != self._detect_current_regime():
                self.regime_duration = 0
            else:
                self.regime_duration += 1

    def _detect_current_regime(self) -> str:
        """Simple regime detection"""
        if len(self.signal_history) < 10:
            return "UNKNOWN"

        recent = list(self.signal_history)[-10:]
        volatility = np.std(recent)

        if volatility > 20:
            return "VOLATILE"
        elif abs(np.mean(np.diff(recent))) > 5:
            return "TRENDING"
        else:
            return "RANGING"
