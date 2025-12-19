#!/usr/bin/env python3
"""
Adaptive Leverage Optimizer
===========================

Dynamically adjusts leverage based on L3 microstructure timing and market conditions.
Optimizes risk-adjusted returns using real-time market signals.
"""

import time
import numpy as np
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque

from ..strategies.advanced_l2_combo_scanner import L2ComboMetrics

logger = logging.getLogger(__name__)


@dataclass
class LeverageSignals:
    """Adaptive leverage adjustment signals"""

    recommended_leverage: float
    base_leverage: float
    timing_multiplier: float  # 0.5-2.0
    volatility_multiplier: float  # 0.5-2.0
    liquidity_multiplier: float  # 0.5-2.0
    confidence_multiplier: float  # 0.5-2.0
    regime_multiplier: float  # 0.5-2.0
    adjustment_reason: str
    confidence_score: float  # 0-1
    risk_level: str  # low, medium, high, extreme
    max_drawdown_risk: float  # Estimated max drawdown risk
    expected_sharpe_ratio: float  # Expected risk-adjusted return
    timestamp: float = field(default_factory=time.time)


@dataclass
class LeveragePerformance:
    """Historical leverage performance tracking"""

    leverage_used: float
    returns_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    volatility_pct: float
    timing_score: float
    vpin_score: float
    duration_minutes: int
    profitability: bool
    timestamp: float = field(default_factory=time.time)


class AdaptiveLeverageOptimizer:
    """Advanced adaptive leverage optimization using L3 market signals"""

    def __init__(
        self,
        base_leverage: float = 10.0,
        max_leverage: float = 125.0,
        min_leverage: float = 1.0,
    ):
        """
        Initialize adaptive leverage optimizer

        Args:
            base_leverage: Default leverage to use
            max_leverage: Maximum allowed leverage (exchange limit)
            min_leverage: Minimum allowed leverage
        """
        self.base_leverage = base_leverage
        self.max_leverage = max_leverage
        self.min_leverage = min_leverage

        # Performance tracking
        self.leverage_history: deque = deque(maxlen=1000)
        self.performance_history: deque = deque(maxlen=500)
        self.current_leverage: float = base_leverage
        self.last_adjustment_time: float = 0

        # Optimization parameters
        self.adjustment_interval_seconds: int = (
            300  # 5 minutes minimum between adjustments
        )
        self.performance_lookback: int = 20  # Number of recent periods to evaluate

        # Signal weights (sum to 1.0)
        self.timing_weight = 0.30  # Microstructure timing
        self.volatility_weight = 0.25  # Market volatility
        self.liquidity_weight = 0.20  # Market liquidity
        self.confidence_weight = 0.15  # L3 confidence
        self.regime_weight = 0.10  # Market regime

        # Risk thresholds
        self.max_drawdown_threshold = 0.15  # 15% max drawdown
        self.volatility_threshold = 0.05  # 5% daily volatility
        self.vpin_crisis_threshold = 0.8  # High informed trading

    def calculate_optimal_leverage(
        self,
        l3_metrics: L2ComboMetrics,
        current_volatility: float = 0.02,
        market_regime: str = "normal",
        force_update: bool = False,
    ) -> LeverageSignals:
        """
        Calculate optimal leverage based on L3 market signals

        Args:
            l3_metrics: Current L2ComboMetrics with L3 analysis
            current_volatility: Current market volatility (daily)
            market_regime: Current market regime classification
            force_update: Force leverage update regardless of timing

        Returns:
            LeverageSignals with optimal leverage recommendation
        """
        try:
            current_time = time.time()

            # Check adjustment interval
            if (
                not force_update
                and (current_time - self.last_adjustment_time)
                < self.adjustment_interval_seconds
            ):
                return self._get_current_leverage_signals()

            # Extract L3 signals
            timing_score = getattr(l3_metrics, "microstructure_timing_score", 0.5)
            vpin_score = getattr(l3_metrics, "vpin_score", 0.5)
            l3_confidence = getattr(l3_metrics, "l3_enhanced_confidence", 0.5)
            market_impact = getattr(l3_metrics, "market_impact_score", 0.5)
            trade_intensity = getattr(l3_metrics, "trade_intensity", 1.0)

            # Calculate individual multipliers

            # 1. Timing multiplier (better timing = higher leverage)
            timing_multiplier = self._calculate_timing_multiplier(
                timing_score, trade_intensity
            )

            # 2. Volatility multiplier (higher volatility = lower leverage)
            volatility_multiplier = self._calculate_volatility_multiplier(
                current_volatility
            )

            # 3. Liquidity multiplier (better liquidity = higher leverage)
            liquidity_multiplier = self._calculate_liquidity_multiplier(
                market_impact, l3_confidence
            )

            # 4. Confidence multiplier (higher confidence = higher leverage)
            confidence_multiplier = self._calculate_confidence_multiplier(
                l3_confidence, vpin_score
            )

            # 5. Regime multiplier (regime-specific adjustments)
            regime_multiplier = self._calculate_regime_multiplier(
                market_regime, vpin_score
            )

            # Calculate weighted leverage multiplier
            weighted_multiplier = (
                timing_multiplier * self.timing_weight
                + volatility_multiplier * self.volatility_weight
                + liquidity_multiplier * self.liquidity_weight
                + confidence_multiplier * self.confidence_weight
                + regime_multiplier * self.regime_weight
            )

            # Calculate optimal leverage
            optimal_leverage = self.base_leverage * weighted_multiplier
            optimal_leverage = max(
                self.min_leverage, min(optimal_leverage, self.max_leverage)
            )

            # Determine adjustment reason
            adjustment_reason = self._determine_adjustment_reason(
                timing_multiplier,
                volatility_multiplier,
                liquidity_multiplier,
                confidence_multiplier,
                regime_multiplier,
            )

            # Calculate confidence score
            confidence_score = self._calculate_leverage_confidence(
                timing_score, vpin_score, l3_confidence, market_impact
            )

            # Determine risk level
            risk_level = self._determine_risk_level(
                optimal_leverage, vpin_score, current_volatility
            )

            # Estimate performance metrics
            expected_drawdown = self._estimate_max_drawdown(
                optimal_leverage, current_volatility, vpin_score
            )
            expected_sharpe = self._estimate_sharpe_ratio(
                optimal_leverage, timing_score, l3_confidence
            )

            # Create leverage signals
            signals = LeverageSignals(
                recommended_leverage=optimal_leverage,
                base_leverage=self.base_leverage,
                timing_multiplier=timing_multiplier,
                volatility_multiplier=volatility_multiplier,
                liquidity_multiplier=liquidity_multiplier,
                confidence_multiplier=confidence_multiplier,
                regime_multiplier=regime_multiplier,
                adjustment_reason=adjustment_reason,
                confidence_score=confidence_score,
                risk_level=risk_level,
                max_drawdown_risk=expected_drawdown,
                expected_sharpe_ratio=expected_sharpe,
                timestamp=current_time,
            )

            # Update current leverage if significant change
            leverage_change_pct = (
                abs(optimal_leverage - self.current_leverage) / self.current_leverage
            )
            if leverage_change_pct > 0.1:  # More than 10% change
                self.current_leverage = optimal_leverage
                self.last_adjustment_time = current_time

                logger.info(
                    f"🎯 LEVERAGE ADJUSTMENT: {self.current_leverage:.1f}x → {optimal_leverage:.1f}x "
                    f"(confidence: {confidence_score:.3f}, reason: {adjustment_reason})"
                )

            return signals

        except Exception as e:
            logger.error(f"❌ Leverage optimization failed: {e}")
            return self._get_fallback_leverage_signals()

    def _calculate_timing_multiplier(
        self, timing_score: float, trade_intensity: float
    ) -> float:
        """Calculate leverage multiplier based on microstructure timing"""
        # Excellent timing allows higher leverage
        if timing_score > 0.8 and trade_intensity > 0.5:
            return 1.5  # 50% increase
        elif timing_score > 0.6 and trade_intensity > 0.3:
            return 1.2  # 20% increase
        elif timing_score < 0.3 or trade_intensity < 0.1:
            return 0.7  # 30% decrease
        else:
            return 1.0  # No change

    def _calculate_volatility_multiplier(self, volatility: float) -> float:
        """Calculate leverage multiplier based on market volatility"""
        # Higher volatility requires lower leverage
        if volatility > self.volatility_threshold * 2:  # Very high volatility
            return 0.5  # 50% reduction
        elif volatility > self.volatility_threshold:  # High volatility
            return 0.8  # 20% reduction
        elif volatility < self.volatility_threshold * 0.5:  # Low volatility
            return 1.3  # 30% increase
        else:
            return 1.0  # No change

    def _calculate_liquidity_multiplier(
        self, market_impact: float, confidence: float
    ) -> float:
        """Calculate leverage multiplier based on market liquidity"""
        # Better liquidity (lower impact) allows higher leverage
        if market_impact < 0.2 and confidence > 0.7:  # Excellent liquidity
            return 1.4  # 40% increase
        elif market_impact < 0.4 and confidence > 0.5:  # Good liquidity
            return 1.1  # 10% increase
        elif market_impact > 0.8:  # Poor liquidity
            return 0.6  # 40% reduction
        else:
            return 1.0  # No change

    def _calculate_confidence_multiplier(
        self, l3_confidence: float, vpin_score: float
    ) -> float:
        """Calculate leverage multiplier based on signal confidence"""
        # High confidence and low informed trading allows higher leverage
        if l3_confidence > 0.8 and vpin_score < 0.3:
            return 1.3  # 30% increase
        elif l3_confidence > 0.6 and vpin_score < 0.5:
            return 1.1  # 10% increase
        elif vpin_score > self.vpin_crisis_threshold:  # High informed trading
            return 0.5  # 50% reduction
        elif l3_confidence < 0.3:
            return 0.8  # 20% reduction
        else:
            return 1.0  # No change

    def _calculate_regime_multiplier(self, regime: str, vpin_score: float) -> float:
        """Calculate leverage multiplier based on market regime"""
        # Regime-specific leverage adjustments
        if regime == "bull_volatile":
            return 0.8  # Reduce in volatile bull markets
        elif regime == "bull_stable":
            return 1.2  # Increase in stable bull markets
        elif regime == "bear_volatile":
            return 0.6  # Significant reduction in volatile bear markets
        elif regime == "bear_stable":
            return 0.9  # Slight reduction in stable bear markets
        elif regime == "liquidity_crisis":
            return 0.3  # Major reduction in liquidity crisis
        elif regime == "sideways_choppy":
            return 0.7  # Reduce in choppy markets
        elif regime == "institutional_accumulation":
            return 1.1  # Slight increase during institutional accumulation
        else:  # sideways_low or normal
            return 1.0  # No change

    def _determine_adjustment_reason(
        self,
        timing_mult: float,
        volatility_mult: float,
        liquidity_mult: float,
        confidence_mult: float,
        regime_mult: float,
    ) -> str:
        """Determine primary reason for leverage adjustment"""
        reasons = []

        if timing_mult > 1.2:
            reasons.append("excellent_timing")
        elif timing_mult < 0.8:
            reasons.append("poor_timing")

        if volatility_mult > 1.2:
            reasons.append("low_volatility")
        elif volatility_mult < 0.8:
            reasons.append("high_volatility")

        if liquidity_mult > 1.2:
            reasons.append("high_liquidity")
        elif liquidity_mult < 0.8:
            reasons.append("low_liquidity")

        if confidence_mult > 1.2:
            reasons.append("high_confidence")
        elif confidence_mult < 0.8:
            reasons.append("low_confidence")

        if regime_mult != 1.0:
            reasons.append("regime_adjustment")

        return ", ".join(reasons) if reasons else "no_change"

    def _calculate_leverage_confidence(
        self,
        timing_score: float,
        vpin_score: float,
        l3_confidence: float,
        market_impact: float,
    ) -> float:
        """Calculate confidence in leverage recommendation (0-1)"""
        # Base confidence from signal strength
        signal_confidence = np.mean(
            [
                timing_score,
                1.0 - vpin_score,  # Invert VPIN (lower is better)
                l3_confidence,
                1.0 - market_impact,  # Invert impact (lower is better)
            ]
        )

        # Historical performance adjustment
        if len(self.performance_history) >= 10:
            recent_performance = list(self.performance_history)[-10:]
            success_rate = sum(1 for p in recent_performance if p.profitability) / len(
                recent_performance
            )
            signal_confidence = signal_confidence * (0.5 + 0.5 * success_rate)

        return max(0.1, min(1.0, signal_confidence))

    def _determine_risk_level(
        self, leverage: float, vpin_score: float, volatility: float
    ) -> str:
        """Determine risk level based on leverage and market conditions"""
        # Calculate risk score
        leverage_risk = leverage / self.max_leverage
        vpin_risk = vpin_score
        volatility_risk = min(volatility / self.volatility_threshold, 1.0)

        total_risk = leverage_risk * 0.4 + vpin_risk * 0.3 + volatility_risk * 0.3

        if total_risk > 0.8:
            return "extreme"
        elif total_risk > 0.6:
            return "high"
        elif total_risk > 0.3:
            return "medium"
        else:
            return "low"

    def _estimate_max_drawdown(
        self, leverage: float, volatility: float, vpin_score: float
    ) -> float:
        """Estimate maximum drawdown risk"""
        # Base drawdown from leverage and volatility
        base_drawdown = leverage * volatility * 2.0  # 2-sigma event

        # VPIN adjustment (higher informed trading increases drawdown risk)
        vpin_adjustment = 1.0 + vpin_score

        estimated_drawdown = base_drawdown * vpin_adjustment
        return min(estimated_drawdown, 0.5)  # Cap at 50%

    def _estimate_sharpe_ratio(
        self, leverage: float, timing_score: float, confidence: float
    ) -> float:
        """Estimate expected Sharpe ratio"""
        # Base expected return from leverage
        base_return = 0.001 * leverage  # 0.1% per unit of leverage

        # Timing and confidence adjustments
        timing_boost = timing_score * 0.5
        confidence_boost = confidence * 0.3

        expected_return = base_return * (1.0 + timing_boost + confidence_boost)

        # Assume volatility scales with leverage
        expected_volatility = 0.02 * np.sqrt(leverage / 10.0)

        if expected_volatility > 0:
            sharpe_ratio = expected_return / expected_volatility
        else:
            sharpe_ratio = 0.0

        return max(-2.0, min(5.0, sharpe_ratio))  # Reasonable bounds

    def record_leverage_performance(
        self,
        leverage_used: float,
        returns_pct: float,
        max_drawdown_pct: float,
        volatility_pct: float,
        timing_score: float,
        vpin_score: float,
        duration_minutes: int,
    ) -> LeveragePerformance:
        """
        Record performance of leverage usage for optimization

        Args:
            leverage_used: Leverage that was used
            returns_pct: Percentage returns achieved
            max_drawdown_pct: Maximum drawdown experienced
            volatility_pct: Volatility during period
            timing_score: Average timing score during period
            vpin_score: Average VPIN during period
            duration_minutes: Duration of leverage usage

        Returns:
            LeveragePerformance record
        """
        try:
            # Calculate Sharpe ratio
            if volatility_pct > 0:
                sharpe_ratio = returns_pct / volatility_pct
            else:
                sharpe_ratio = 0.0

            # Determine profitability
            profitability = returns_pct > 0

            # Create performance record
            performance = LeveragePerformance(
                leverage_used=leverage_used,
                returns_pct=returns_pct,
                max_drawdown_pct=max_drawdown_pct,
                sharpe_ratio=sharpe_ratio,
                volatility_pct=volatility_pct,
                timing_score=timing_score,
                vpin_score=vpin_score,
                duration_minutes=duration_minutes,
                profitability=profitability,
            )

            # Store in history
            self.performance_history.append(performance)

            # Log performance
            if profitability:
                logger.info(
                    f"✅ Leverage Performance: {leverage_used:.1f}x → "
                    f"Returns: {returns_pct:.2f}%, Sharpe: {sharpe_ratio:.2f}"
                )
            else:
                logger.warning(
                    f"❌ Leverage Performance: {leverage_used:.1f}x → "
                    f"Returns: {returns_pct:.2f}%, Drawdown: {max_drawdown_pct:.2f}%"
                )

            return performance

        except Exception as e:
            logger.error(f"❌ Leverage performance recording failed: {e}")
            return None

    def get_leverage_recommendations(self) -> List[str]:
        """Get recommendations for leverage optimization"""
        recommendations = []

        try:
            if len(self.performance_history) < 10:
                recommendations.append(
                    "📊 Need more performance data for reliable recommendations"
                )
                return recommendations

            # Analyze recent performance
            recent_performance = list(self.performance_history)[-20:]

            # Check if current leverage is optimal
            avg_returns_by_leverage = {}
            for perf in recent_performance:
                leverage_bucket = (
                    int(perf.leverage_used / 5) * 5
                )  # Group by 5x leverage
                if leverage_bucket not in avg_returns_by_leverage:
                    avg_returns_by_leverage[leverage_bucket] = []
                avg_returns_by_leverage[leverage_bucket].append(perf.returns_pct)

            if avg_returns_by_leverage:
                best_leverage_bucket = max(
                    avg_returns_by_leverage.keys(),
                    key=lambda x: np.mean(avg_returns_by_leverage[x]),
                )
                current_bucket = int(self.current_leverage / 5) * 5

                if best_leverage_bucket != current_bucket:
                    recommendations.append(
                        f"🎯 Consider adjusting leverage from {current_bucket}x to {best_leverage_bucket}x "
                        f"based on recent performance"
                    )

            # Risk-based recommendations
            high_drawdown_periods = [
                p for p in recent_performance if p.max_drawdown_pct > 0.1
            ]
            if len(high_drawdown_periods) > len(recent_performance) * 0.3:
                recommendations.append(
                    "⚠️ High drawdown frequency - consider reducing leverage"
                )

            # VPIN-based recommendations
            high_vpin_periods = [p for p in recent_performance if p.vpin_score > 0.7]
            if len(high_vpin_periods) > len(recent_performance) * 0.4:
                recommendations.append(
                    "🎯 Poor performance during high VPIN - consider VPIN-aware leverage reduction"
                )

            # Timing-based recommendations
            low_timing_periods = [p for p in recent_performance if p.timing_score < 0.3]
            if len(low_timing_periods) > len(recent_performance) * 0.3:
                recommendations.append(
                    "⏰ Poor performance during low timing scores - consider timing-based leverage scaling"
                )

        except Exception as e:
            logger.error(f"❌ Leverage recommendations failed: {e}")
            recommendations.append("❌ Error generating recommendations")

        return recommendations

    def _get_current_leverage_signals(self) -> LeverageSignals:
        """Get current leverage signals without updating"""
        return LeverageSignals(
            recommended_leverage=self.current_leverage,
            base_leverage=self.base_leverage,
            timing_multiplier=1.0,
            volatility_multiplier=1.0,
            liquidity_multiplier=1.0,
            confidence_multiplier=1.0,
            regime_multiplier=1.0,
            adjustment_reason="no_change",
            confidence_score=0.8,
            risk_level="medium",
            max_drawdown_risk=0.05,
            expected_sharpe_ratio=1.0,
        )

    def _get_fallback_leverage_signals(self) -> LeverageSignals:
        """Get fallback leverage signals when optimization fails"""
        return LeverageSignals(
            recommended_leverage=self.base_leverage,
            base_leverage=self.base_leverage,
            timing_multiplier=1.0,
            volatility_multiplier=1.0,
            liquidity_multiplier=1.0,
            confidence_multiplier=1.0,
            regime_multiplier=1.0,
            adjustment_reason="fallback_error",
            confidence_score=0.3,
            risk_level="medium",
            max_drawdown_risk=0.1,
            expected_sharpe_ratio=0.5,
        )
