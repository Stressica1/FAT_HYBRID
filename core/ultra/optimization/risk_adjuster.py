#!/usr/bin/env python3
"""
Risk Limit Auto-Adjuster
========================

Automatically adjusts risk limits based on L3 confidence and market conditions.
Dynamic risk management for optimal capital utilization.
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
class RiskLimits:
    """Current risk limits configuration"""

    max_position_size_pct: float  # Max position size as % of portfolio
    max_daily_loss_pct: float  # Max daily loss as % of portfolio
    max_leverage: float  # Maximum leverage allowed
    max_concurrent_positions: int  # Maximum number of concurrent positions
    stop_loss_pct: float  # Default stop loss percentage
    confidence_threshold: float  # Minimum confidence for new positions

    def copy(self) -> "RiskLimits":
        """Create a copy of risk limits"""
        return RiskLimits(
            max_position_size_pct=self.max_position_size_pct,
            max_daily_loss_pct=self.max_daily_loss_pct,
            max_leverage=self.max_leverage,
            max_concurrent_positions=self.max_concurrent_positions,
            stop_loss_pct=self.stop_loss_pct,
            confidence_threshold=self.confidence_threshold,
        )


@dataclass
class RiskAdjustmentSignals:
    """Risk limit adjustment signals"""

    original_limits: RiskLimits
    adjusted_limits: RiskLimits
    adjustment_reason: str
    confidence_score: float  # 0-1
    market_condition: str  # normal, volatile, crisis, excellent
    vpin_adjustment: float  # VPIN-based multiplier
    timing_adjustment: float  # Timing-based multiplier
    liquidity_adjustment: float  # Liquidity-based multiplier
    regime_adjustment: float  # Regime-based multiplier
    overall_adjustment: float  # Combined multiplier
    risk_level: str  # low, medium, high, extreme
    recommendations: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class RiskLimitAutoAdjuster:
    """Dynamic risk limit adjustment based on L3 market signals"""

    def __init__(self, base_limits: RiskLimits = None):
        """
        Initialize risk limit auto-adjuster

        Args:
            base_limits: Base risk limits to start from
        """
        self.base_limits = base_limits or RiskLimits(
            max_position_size_pct=0.05,  # 5% max position
            max_daily_loss_pct=0.02,  # 2% max daily loss
            max_leverage=20.0,  # 20x max leverage
            max_concurrent_positions=5,  # 5 max positions
            stop_loss_pct=0.03,  # 3% stop loss
            confidence_threshold=0.6,  # 60% confidence threshold
        )

        self.current_limits = self.base_limits.copy()
        self.adjustment_history: deque = deque(maxlen=100)
        self.last_adjustment_time: float = 0

        # Adjustment parameters
        self.adjustment_interval_seconds: int = 300  # 5 minutes between adjustments
        self.vpin_crisis_threshold: float = 0.8  # VPIN threshold for crisis
        self.timing_excellent_threshold: float = (
            0.8  # Timing threshold for excellent conditions
        )
        self.liquidity_poor_threshold: float = (
            0.2  # Liquidity threshold for poor conditions
        )

        # Adjustment weights
        self.vpin_weight = 0.35  # VPIN impact on risk
        self.timing_weight = 0.25  # Timing impact on risk
        self.liquidity_weight = 0.25  # Liquidity impact on risk
        self.regime_weight = 0.15  # Regime impact on risk

    def calculate_risk_adjustment(
        self,
        l3_metrics: L2ComboMetrics,
        market_regime: str = "normal",
        current_portfolio_value: float = 100000.0,
        current_daily_pnl: float = 0.0,
        force_update: bool = False,
    ) -> RiskAdjustmentSignals:
        """
        Calculate risk limit adjustments based on L3 signals

        Args:
            l3_metrics: Current L2ComboMetrics with L3 analysis
            market_regime: Current market regime
            current_portfolio_value: Current portfolio value
            current_daily_pnl: Current daily P&L
            force_update: Force adjustment regardless of timing

        Returns:
            RiskAdjustmentSignals with adjusted limits
        """
        try:
            current_time = time.time()

            # Check adjustment interval
            if (
                not force_update
                and (current_time - self.last_adjustment_time)
                < self.adjustment_interval_seconds
            ):
                return self._get_current_adjustment_signals()

            # Extract L3 signals
            vpin_score = getattr(l3_metrics, "vpin_score", 0.5)
            timing_score = getattr(l3_metrics, "microstructure_timing_score", 0.5)
            liquidity_score = 1.0 - getattr(l3_metrics, "market_impact_score", 0.5)
            l3_confidence = getattr(l3_metrics, "l3_enhanced_confidence", 0.5)

            # Calculate individual adjustments

            # 1. VPIN adjustment (higher VPIN = more conservative)
            vpin_adjustment = self._calculate_vpin_adjustment(vpin_score)

            # 2. Timing adjustment (better timing = less conservative)
            timing_adjustment = self._calculate_timing_adjustment(timing_score)

            # 3. Liquidity adjustment (better liquidity = less conservative)
            liquidity_adjustment = self._calculate_liquidity_adjustment(liquidity_score)

            # 4. Regime adjustment
            regime_adjustment = self._calculate_regime_adjustment(
                market_regime, vpin_score
            )

            # Calculate overall adjustment
            overall_adjustment = (
                vpin_adjustment * self.vpin_weight
                + timing_adjustment * self.timing_weight
                + liquidity_adjustment * self.liquidity_weight
                + regime_adjustment * self.regime_weight
            )

            # Determine market condition
            market_condition = self._determine_market_condition(
                vpin_score, timing_score, liquidity_score, overall_adjustment
            )

            # Calculate adjusted limits
            adjusted_limits = self._apply_adjustment(
                self.base_limits, overall_adjustment
            )

            # Apply daily loss constraint
            if (
                current_daily_pnl
                < -self.base_limits.max_daily_loss_pct * current_portfolio_value
            ):
                adjusted_limits = self._apply_emergency_constraints(adjusted_limits)

            # Calculate confidence score
            confidence_score = self._calculate_adjustment_confidence(
                vpin_score, timing_score, liquidity_score, l3_confidence
            )

            # Determine risk level
            risk_level = self._determine_risk_level(
                overall_adjustment, vpin_score, market_condition
            )

            # Generate recommendations
            recommendations = self._generate_risk_recommendations(
                market_condition, risk_level, overall_adjustment, vpin_score
            )

            # Create adjustment signals
            signals = RiskAdjustmentSignals(
                original_limits=self.base_limits.copy(),
                adjusted_limits=adjusted_limits,
                adjustment_reason=self._generate_adjustment_reason(
                    vpin_adjustment,
                    timing_adjustment,
                    liquidity_adjustment,
                    regime_adjustment,
                ),
                confidence_score=confidence_score,
                market_condition=market_condition,
                vpin_adjustment=vpin_adjustment,
                timing_adjustment=timing_adjustment,
                liquidity_adjustment=liquidity_adjustment,
                regime_adjustment=regime_adjustment,
                overall_adjustment=overall_adjustment,
                risk_level=risk_level,
                recommendations=recommendations,
            )

            # Update current limits if significant change
            if self._is_significant_adjustment(overall_adjustment):
                self.current_limits = adjusted_limits.copy()
                self.last_adjustment_time = current_time

                logger.info(
                    f"🛡️ RISK LIMITS ADJUSTED: {overall_adjustment:.3f}x multiplier "
                    f"(condition: {market_condition}, risk: {risk_level})"
                )

            # Store in history
            self.adjustment_history.append(signals)

            return signals

        except Exception as e:
            logger.error(f"❌ Risk adjustment calculation failed: {e}")
            return self._get_fallback_adjustment_signals()

    def _calculate_vpin_adjustment(self, vpin_score: float) -> float:
        """Calculate risk adjustment based on VPIN"""
        if vpin_score > self.vpin_crisis_threshold:
            return 0.3  # Very conservative during high informed trading
        elif vpin_score > 0.6:
            return 0.6  # Conservative during high informed trading
        elif vpin_score > 0.4:
            return 0.8  # Moderately conservative
        elif vpin_score < 0.2:
            return 1.3  # Less conservative during low informed trading
        else:
            return 1.0  # Normal conditions

    def _calculate_timing_adjustment(self, timing_score: float) -> float:
        """Calculate risk adjustment based on microstructure timing"""
        if timing_score > self.timing_excellent_threshold:
            return 1.2  # Less conservative with excellent timing
        elif timing_score > 0.6:
            return 1.1  # Slightly less conservative
        elif timing_score < 0.3:
            return 0.7  # More conservative with poor timing
        else:
            return 1.0  # Normal conditions

    def _calculate_liquidity_adjustment(self, liquidity_score: float) -> float:
        """Calculate risk adjustment based on market liquidity"""
        if liquidity_score > 0.8:
            return 1.2  # Less conservative with excellent liquidity
        elif liquidity_score > 0.6:
            return 1.1  # Slightly less conservative
        elif liquidity_score < self.liquidity_poor_threshold:
            return 0.5  # Very conservative with poor liquidity
        else:
            return 1.0  # Normal conditions

    def _calculate_regime_adjustment(self, regime: str, vpin_score: float) -> float:
        """Calculate risk adjustment based on market regime"""
        regime_multipliers = {
            "bull_volatile": 0.8,
            "bull_stable": 1.1,
            "bear_volatile": 0.6,
            "bear_stable": 0.9,
            "liquidity_crisis": 0.2,
            "sideways_choppy": 0.7,
            "institutional_accumulation": 1.0,
            "sideways_low": 1.0,
            "normal": 1.0,
        }

        base_multiplier = regime_multipliers.get(regime, 1.0)

        # Additional VPIN adjustment for crisis regimes
        if regime == "liquidity_crisis" or vpin_score > self.vpin_crisis_threshold:
            base_multiplier *= 0.5

        return base_multiplier

    def _determine_market_condition(
        self,
        vpin_score: float,
        timing_score: float,
        liquidity_score: float,
        adjustment: float,
    ) -> str:
        """Determine overall market condition"""
        if vpin_score > self.vpin_crisis_threshold and adjustment < 0.5:
            return "crisis"
        elif adjustment > 1.2 and timing_score > 0.8 and liquidity_score > 0.8:
            return "excellent"
        elif vpin_score > 0.7 or adjustment < 0.7:
            return "volatile"
        else:
            return "normal"

    def _apply_adjustment(
        self, base_limits: RiskLimits, multiplier: float
    ) -> RiskLimits:
        """Apply adjustment multiplier to risk limits"""
        return RiskLimits(
            max_position_size_pct=base_limits.max_position_size_pct * multiplier,
            max_daily_loss_pct=base_limits.max_daily_loss_pct * multiplier,
            max_leverage=base_limits.max_leverage * multiplier,
            max_concurrent_positions=max(
                1, int(base_limits.max_concurrent_positions * multiplier)
            ),
            stop_loss_pct=base_limits.stop_loss_pct
            * (2.0 - multiplier),  # Tighter stops when conservative
            confidence_threshold=base_limits.confidence_threshold
            * (2.0 - multiplier),  # Higher threshold when conservative
        )

    def _apply_emergency_constraints(self, limits: RiskLimits) -> RiskLimits:
        """Apply emergency constraints during significant losses"""
        return RiskLimits(
            max_position_size_pct=min(
                limits.max_position_size_pct, 0.02
            ),  # Max 2% position
            max_daily_loss_pct=limits.max_daily_loss_pct
            * 0.5,  # Halve daily loss limit
            max_leverage=min(limits.max_leverage, 10.0),  # Max 10x leverage
            max_concurrent_positions=min(
                limits.max_concurrent_positions, 3
            ),  # Max 3 positions
            stop_loss_pct=limits.stop_loss_pct * 0.7,  # Tighter stops
            confidence_threshold=max(
                limits.confidence_threshold, 0.8
            ),  # Higher confidence threshold
        )

    def _calculate_adjustment_confidence(
        self,
        vpin_score: float,
        timing_score: float,
        liquidity_score: float,
        l3_confidence: float,
    ) -> float:
        """Calculate confidence in risk adjustment"""
        signal_quality = np.mean(
            [
                1.0 - vpin_score,  # Lower VPIN is better
                timing_score,
                liquidity_score,
                l3_confidence,
            ]
        )

        return max(0.1, min(1.0, signal_quality))

    def _determine_risk_level(
        self, adjustment: float, vpin_score: float, condition: str
    ) -> str:
        """Determine overall risk level"""
        if condition == "crisis" or vpin_score > self.vpin_crisis_threshold:
            return "extreme"
        elif adjustment < 0.6:
            return "high"
        elif adjustment < 0.9:
            return "medium"
        else:
            return "low"

    def _generate_risk_recommendations(
        self, condition: str, risk_level: str, adjustment: float, vpin_score: float
    ) -> List[str]:
        """Generate risk management recommendations"""
        recommendations = []

        if condition == "crisis":
            recommendations.extend(
                [
                    "🚨 CRISIS: Reduce all positions immediately",
                    "💰 Preserve capital above all else",
                    "⏸️ Consider pausing trading until stability returns",
                ]
            )
        elif condition == "volatile":
            recommendations.extend(
                [
                    "⚠️ VOLATILE: Reduce position sizes by 50%",
                    "🛡️ Use tighter stop losses",
                    "📊 Monitor VPIN closely for informed trading",
                ]
            )
        elif condition == "excellent":
            recommendations.extend(
                [
                    "✅ EXCELLENT: Normal position sizes appropriate",
                    "🎯 Consider slight position size increase",
                    "⚡ Take advantage of favorable conditions",
                ]
            )

        if vpin_score > 0.7:
            recommendations.append(
                "🎯 High VPIN detected - wait for lower informed trading periods"
            )

        if risk_level == "extreme":
            recommendations.append(
                "🛑 EXTREME RISK: Emergency risk protocols activated"
            )

        return recommendations

    def _generate_adjustment_reason(
        self,
        vpin_adj: float,
        timing_adj: float,
        liquidity_adj: float,
        regime_adj: float,
    ) -> str:
        """Generate reason for risk adjustment"""
        reasons = []

        if vpin_adj != 1.0:
            reasons.append(f"vpin_{vpin_adj:.1f}")
        if timing_adj != 1.0:
            reasons.append(f"timing_{timing_adj:.1f}")
        if liquidity_adj != 1.0:
            reasons.append(f"liquidity_{liquidity_adj:.1f}")
        if regime_adj != 1.0:
            reasons.append(f"regime_{regime_adj:.1f}")

        return ", ".join(reasons) if reasons else "no_adjustment"

    def _is_significant_adjustment(self, adjustment: float) -> bool:
        """Check if adjustment is significant enough to apply"""
        return abs(adjustment - 1.0) > 0.1  # More than 10% change

    def _get_current_adjustment_signals(self) -> RiskAdjustmentSignals:
        """Get current adjustment signals without updating"""
        return RiskAdjustmentSignals(
            original_limits=self.base_limits.copy(),
            adjusted_limits=self.current_limits.copy(),
            adjustment_reason="no_change",
            confidence_score=0.8,
            market_condition="normal",
            vpin_adjustment=1.0,
            timing_adjustment=1.0,
            liquidity_adjustment=1.0,
            regime_adjustment=1.0,
            overall_adjustment=1.0,
            risk_level="medium",
        )

    def _get_fallback_adjustment_signals(self) -> RiskAdjustmentSignals:
        """Get fallback adjustment signals when calculation fails"""
        conservative_limits = RiskLimits(
            max_position_size_pct=0.02,  # Very conservative
            max_daily_loss_pct=0.01,
            max_leverage=10.0,
            max_concurrent_positions=3,
            stop_loss_pct=0.02,
            confidence_threshold=0.8,
        )

        return RiskAdjustmentSignals(
            original_limits=self.base_limits.copy(),
            adjusted_limits=conservative_limits,
            adjustment_reason="fallback_error",
            confidence_score=0.3,
            market_condition="unknown",
            vpin_adjustment=0.5,
            timing_adjustment=0.5,
            liquidity_adjustment=0.5,
            regime_adjustment=0.5,
            overall_adjustment=0.5,
            risk_level="high",
            recommendations=["⚠️ Using conservative fallback limits due to error"],
        )

    def get_current_limits(self) -> RiskLimits:
        """Get current risk limits"""
        return self.current_limits.copy()

    def reset_to_base_limits(self):
        """Reset risk limits to base configuration"""
        self.current_limits = self.base_limits.copy()
        logger.info("🔄 Risk limits reset to base configuration")

    def get_adjustment_summary(self) -> Dict[str, Any]:
        """Get summary of recent risk adjustments"""
        if not self.adjustment_history:
            return {"message": "No adjustment history available"}

        recent_adjustments = list(self.adjustment_history)[-10:]

        return {
            "total_adjustments": len(self.adjustment_history),
            "recent_adjustments": len(recent_adjustments),
            "current_multiplier": (
                recent_adjustments[-1].overall_adjustment if recent_adjustments else 1.0
            ),
            "current_risk_level": (
                recent_adjustments[-1].risk_level if recent_adjustments else "medium"
            ),
            "current_market_condition": (
                recent_adjustments[-1].market_condition
                if recent_adjustments
                else "normal"
            ),
            "average_confidence": np.mean(
                [adj.confidence_score for adj in recent_adjustments]
            ),
            "most_common_condition": (
                max(
                    [adj.market_condition for adj in recent_adjustments],
                    key=lambda x: [
                        adj.market_condition for adj in recent_adjustments
                    ].count(x),
                )
                if recent_adjustments
                else "normal"
            ),
        }
