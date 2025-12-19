#!/usr/bin/env python3
"""
Multi-Timeframe L2/L3 Aggregator
================================

Aggregates L2/L3 market data across multiple timeframes for comprehensive analysis.
Provides temporal context for microstructure signals.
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
class TimeframeMetrics:
    """Metrics for a specific timeframe"""

    timeframe_minutes: int
    avg_vpin: float
    avg_trade_intensity: float
    avg_iceberg_confidence: float
    avg_timing_score: float
    avg_market_impact: float
    volatility_pct: float
    trend_strength: float  # -1 to 1
    momentum_score: float
    sample_count: int
    confidence_score: float
    timestamp: float = field(default_factory=time.time)


@dataclass
class AggregatedSignals:
    """Multi-timeframe aggregated signals"""

    short_term: TimeframeMetrics  # 1-5 minutes
    medium_term: TimeframeMetrics  # 15-60 minutes
    long_term: TimeframeMetrics  # 2-4 hours
    consensus_direction: str  # bullish, bearish, neutral
    consensus_strength: float  # 0-1
    temporal_consistency: float  # 0-1
    regime_transition_probability: float  # 0-1
    optimal_entry_timeframe: str
    risk_assessment: str  # low, medium, high
    trading_recommendations: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class MultiTimeframeAggregator:
    """Multi-timeframe L2/L3 data aggregation and analysis"""

    def __init__(self, history_sizes: Dict[int, int] = None):
        """
        Initialize multi-timeframe aggregator

        Args:
            history_sizes: Mapping of timeframe_minutes to history size
        """
        self.history_sizes = history_sizes or {
            1: 300,  # 1 minute - last 5 hours
            5: 144,  # 5 minutes - last 12 hours
            15: 96,  # 15 minutes - last 24 hours
            60: 48,  # 1 hour - last 2 days
            240: 30,  # 4 hours - last 5 days
        }

        # Data storage by timeframe
        self.timeframe_data: Dict[int, deque] = {}
        self.aggregated_metrics: Dict[int, TimeframeMetrics] = {}

        # Initialize data structures
        for timeframe in self.history_sizes.keys():
            self.timeframe_data[timeframe] = deque(maxlen=self.history_sizes[timeframe])

        # Aggregation parameters
        self.min_samples_for_analysis = 10
        self.consensus_threshold = 0.6  # Minimum agreement for consensus
        self.volatility_threshold = 0.03  # 3% daily volatility threshold

    def add_metrics(
        self, l3_metrics: L2ComboMetrics, timestamp: Optional[float] = None
    ):
        """
        Add L3 metrics to all relevant timeframes

        Args:
            l3_metrics: Current L2ComboMetrics
            timestamp: Timestamp (defaults to current time)
        """
        try:
            if timestamp is None:
                timestamp = time.time()

            # Add to all timeframe data structures
            for timeframe in self.history_sizes.keys():
                self.timeframe_data[timeframe].append(
                    {"metrics": l3_metrics, "timestamp": timestamp}
                )

            # Update aggregated metrics
            self._update_aggregated_metrics()

        except Exception as e:
            logger.error(f"❌ Failed to add metrics to aggregator: {e}")

    def get_multi_timeframe_analysis(
        self, symbol: str = "default"
    ) -> AggregatedSignals:
        """
        Get comprehensive multi-timeframe analysis

        Args:
            symbol: Symbol being analyzed

        Returns:
            AggregatedSignals with multi-timeframe analysis
        """
        try:
            # Calculate timeframe metrics
            short_term = self._calculate_timeframe_metrics(1)  # 1 minute
            medium_term = self._calculate_timeframe_metrics(15)  # 15 minutes
            long_term = self._calculate_timeframe_metrics(60)  # 1 hour

            # Calculate consensus signals
            consensus_direction, consensus_strength = self._calculate_consensus(
                short_term, medium_term, long_term
            )

            # Calculate temporal consistency
            temporal_consistency = self._calculate_temporal_consistency(
                short_term, medium_term, long_term
            )

            # Calculate regime transition probability
            transition_prob = self._calculate_regime_transition_probability(
                short_term, medium_term, long_term
            )

            # Determine optimal entry timeframe
            optimal_timeframe = self._determine_optimal_timeframe(
                short_term, medium_term, long_term
            )

            # Risk assessment
            risk_assessment = self._assess_risk(short_term, medium_term, long_term)

            # Generate trading recommendations
            recommendations = self._generate_recommendations(
                consensus_direction,
                consensus_strength,
                temporal_consistency,
                transition_prob,
                risk_assessment,
            )

            # Create aggregated signals
            signals = AggregatedSignals(
                short_term=short_term,
                medium_term=medium_term,
                long_term=long_term,
                consensus_direction=consensus_direction,
                consensus_strength=consensus_strength,
                temporal_consistency=temporal_consistency,
                regime_transition_probability=transition_prob,
                optimal_entry_timeframe=optimal_timeframe,
                risk_assessment=risk_assessment,
                trading_recommendations=recommendations,
            )

            logger.info(
                f"📊 MULTI-TIMEFRAME ANALYSIS: {consensus_direction} "
                f"(strength: {consensus_strength:.3f}, "
                f"consistency: {temporal_consistency:.3f})"
            )

            return signals

        except Exception as e:
            logger.error(f"❌ Multi-timeframe analysis failed: {e}")
            return self._get_fallback_signals()

    def _calculate_timeframe_metrics(self, timeframe_minutes: int) -> TimeframeMetrics:
        """Calculate metrics for a specific timeframe"""
        try:
            data = list(self.timeframe_data[timeframe_minutes])

            if len(data) < self.min_samples_for_analysis:
                return self._get_empty_timeframe_metrics(timeframe_minutes)

            # Extract metrics
            vpin_scores = [getattr(m["metrics"], "vpin_score", 0.5) for m in data]
            trade_intensities = [
                getattr(m["metrics"], "trade_intensity", 1.0) for m in data
            ]
            iceberg_confidences = [
                getattr(m["metrics"], "iceberg_confidence", 0.3) for m in data
            ]
            timing_scores = [
                getattr(m["metrics"], "microstructure_timing_score", 0.5) for m in data
            ]
            market_impacts = [
                getattr(m["metrics"], "market_impact_score", 0.5) for m in data
            ]

            # Calculate averages
            avg_vpin = np.mean(vpin_scores)
            avg_intensity = np.mean(trade_intensities)
            avg_iceberg = np.mean(iceberg_confidences)
            avg_timing = np.mean(timing_scores)
            avg_impact = np.mean(market_impacts)

            # Calculate volatility (standard deviation of VPIN)
            volatility_pct = np.std(vpin_scores) if len(vpin_scores) > 1 else 0.0

            # Calculate trend strength (using trade flow imbalance if available)
            flow_imbalances = [
                getattr(m["metrics"], "trade_flow_imbalance", 0.0) for m in data
            ]
            trend_strength = np.mean(flow_imbalances) if flow_imbalances else 0.0

            # Calculate momentum (change in trade intensity)
            if len(trade_intensities) > 5:
                recent_intensity = np.mean(trade_intensities[-3:])
                older_intensity = (
                    np.mean(trade_intensities[-10:-3])
                    if len(trade_intensities) > 10
                    else avg_intensity
                )
                momentum_score = (recent_intensity - older_intensity) / max(
                    older_intensity, 0.1
                )
            else:
                momentum_score = 0.0

            # Calculate confidence score
            confidence_score = self._calculate_timeframe_confidence(
                avg_vpin, avg_timing, avg_iceberg, len(data)
            )

            return TimeframeMetrics(
                timeframe_minutes=timeframe_minutes,
                avg_vpin=avg_vpin,
                avg_trade_intensity=avg_intensity,
                avg_iceberg_confidence=avg_iceberg,
                avg_timing_score=avg_timing,
                avg_market_impact=avg_impact,
                volatility_pct=volatility_pct,
                trend_strength=trend_strength,
                momentum_score=momentum_score,
                sample_count=len(data),
                confidence_score=confidence_score,
            )

        except Exception as e:
            logger.error(f"❌ Timeframe {timeframe_minutes}m calculation failed: {e}")
            return self._get_empty_timeframe_metrics(timeframe_minutes)

    def _calculate_consensus(
        self, short: TimeframeMetrics, medium: TimeframeMetrics, long: TimeframeMetrics
    ) -> Tuple[str, float]:
        """Calculate consensus direction and strength across timeframes"""
        try:
            # Get directional signals from each timeframe
            signals = []

            for timeframe in [short, medium, long]:
                if timeframe.trend_strength > 0.1:
                    signals.append("bullish")
                elif timeframe.trend_strength < -0.1:
                    signals.append("bearish")
                else:
                    signals.append("neutral")

            # Calculate consensus
            if not signals:
                return "neutral", 0.0

            # Count votes
            bullish_count = signals.count("bullish")
            bearish_count = signals.count("bearish")
            neutral_count = signals.count("neutral")

            total_signals = len(signals)

            # Determine consensus direction
            if bullish_count > bearish_count and bullish_count > neutral_count:
                consensus_direction = "bullish"
                consensus_strength = bullish_count / total_signals
            elif bearish_count > bullish_count and bearish_count > neutral_count:
                consensus_direction = "bearish"
                consensus_strength = bearish_count / total_signals
            else:
                consensus_direction = "neutral"
                consensus_strength = neutral_count / total_signals

            # Weight by confidence scores
            weighted_strength = (
                (
                    short.confidence_score
                    + medium.confidence_score
                    + long.confidence_score
                )
                / 3.0
            ) * consensus_strength

            return consensus_direction, min(1.0, weighted_strength)

        except Exception as e:
            logger.error(f"❌ Consensus calculation failed: {e}")
            return "neutral", 0.0

    def _calculate_temporal_consistency(
        self, short: TimeframeMetrics, medium: TimeframeMetrics, long: TimeframeMetrics
    ) -> float:
        """Calculate how consistent signals are across timeframes"""
        try:
            # Compare trend directions
            trends = [short.trend_strength, medium.trend_strength, long.trend_strength]

            if len(trends) < 3:
                return 0.5

            # Calculate correlation between timeframes
            short_medium_corr = (
                np.corrcoef([short.trend_strength, medium.trend_strength])[0, 1]
                if not np.isnan(short.trend_strength)
                and not np.isnan(medium.trend_strength)
                else 0
            )
            medium_long_corr = (
                np.corrcoef([medium.trend_strength, long.trend_strength])[0, 1]
                if not np.isnan(medium.trend_strength)
                and not np.isnan(long.trend_strength)
                else 0
            )
            short_long_corr = (
                np.corrcoef([short.trend_strength, long.trend_strength])[0, 1]
                if not np.isnan(short.trend_strength)
                and not np.isnan(long.trend_strength)
                else 0
            )

            # Average correlation
            avg_correlation = np.mean(
                [short_medium_corr, medium_long_corr, short_long_corr]
            )

            # Convert to consistency score (0-1)
            consistency = (avg_correlation + 1.0) / 2.0

            # Weight by confidence
            avg_confidence = (
                short.confidence_score + medium.confidence_score + long.confidence_score
            ) / 3.0
            consistency *= avg_confidence

            return max(0.0, min(1.0, consistency))

        except Exception as e:
            logger.error(f"❌ Temporal consistency calculation failed: {e}")
            return 0.5

    def _calculate_regime_transition_probability(
        self, short: TimeframeMetrics, medium: TimeframeMetrics, long: TimeframeMetrics
    ) -> float:
        """Calculate probability of regime transition"""
        try:
            # High volatility + low consistency = higher transition probability
            volatility_factor = (short.volatility_pct + medium.volatility_pct) / 2.0
            consistency_factor = 1.0 - self._calculate_temporal_consistency(
                short, medium, long
            )

            # Momentum divergence (short vs long momentum)
            momentum_divergence = abs(short.momentum_score - long.momentum_score)

            # Iceberg confidence changes
            iceberg_change = abs(
                short.avg_iceberg_confidence - long.avg_iceberg_confidence
            )

            # Combine factors
            transition_probability = (
                volatility_factor * 0.4
                + consistency_factor * 0.3
                + min(momentum_divergence, 1.0) * 0.2
                + min(iceberg_change, 1.0) * 0.1
            )

            return max(0.0, min(1.0, transition_probability))

        except Exception as e:
            logger.error(f"❌ Regime transition probability calculation failed: {e}")
            return 0.3

    def _determine_optimal_timeframe(
        self, short: TimeframeMetrics, medium: TimeframeMetrics, long: TimeframeMetrics
    ) -> str:
        """Determine optimal timeframe for entry based on current conditions"""
        try:
            # Score each timeframe
            timeframes = [
                ("short_term", short),
                ("medium_term", medium),
                ("long_term", long),
            ]

            best_score = -1
            best_timeframe = "medium_term"

            for name, metrics in timeframes:
                # Higher confidence, lower volatility, better timing = better score
                score = (
                    metrics.confidence_score * 0.4
                    + (
                        1.0
                        - min(metrics.volatility_pct / self.volatility_threshold, 1.0)
                    )
                    * 0.3
                    + metrics.avg_timing_score * 0.2
                    + abs(metrics.trend_strength) * 0.1
                )

                if score > best_score:
                    best_score = score
                    best_timeframe = name

            return best_timeframe

        except Exception as e:
            logger.error(f"❌ Optimal timeframe determination failed: {e}")
            return "medium_term"

    def _assess_risk(
        self, short: TimeframeMetrics, medium: TimeframeMetrics, long: TimeframeMetrics
    ) -> str:
        """Assess overall risk level"""
        try:
            # Risk factors
            volatility_risk = (short.volatility_pct + medium.volatility_pct) / 2.0
            vpin_risk = (short.avg_vpin + medium.avg_vpin) / 2.0
            consistency_risk = 1.0 - self._calculate_temporal_consistency(
                short, medium, long
            )
            transition_risk = self._calculate_regime_transition_probability(
                short, medium, long
            )

            # Combined risk score
            risk_score = (
                min(volatility_risk / self.volatility_threshold, 1.0) * 0.3
                + vpin_risk * 0.3
                + consistency_risk * 0.2
                + transition_risk * 0.2
            )

            if risk_score > 0.7:
                return "high"
            elif risk_score > 0.4:
                return "medium"
            else:
                return "low"

        except Exception as e:
            logger.error(f"❌ Risk assessment failed: {e}")
            return "medium"

    def _generate_recommendations(
        self,
        consensus_direction: str,
        consensus_strength: float,
        temporal_consistency: float,
        transition_probability: float,
        risk_assessment: str,
    ) -> List[str]:
        """Generate trading recommendations based on multi-timeframe analysis"""
        recommendations = []

        # Consensus-based recommendations
        if consensus_strength > 0.7:
            if consensus_direction == "bullish":
                recommendations.append("📈 Strong bullish consensus across timeframes")
            elif consensus_direction == "bearish":
                recommendations.append("📉 Strong bearish consensus across timeframes")
        elif consensus_strength < 0.3:
            recommendations.append("⚠️ Low consensus - consider waiting for clarity")

        # Consistency-based recommendations
        if temporal_consistency > 0.8:
            recommendations.append("✅ High temporal consistency - reliable signals")
        elif temporal_consistency < 0.3:
            recommendations.append("🔄 Low temporal consistency - high uncertainty")

        # Transition risk recommendations
        if transition_probability > 0.7:
            recommendations.append(
                "⚠️ High regime transition probability - reduce exposure"
            )
        elif transition_probability < 0.2:
            recommendations.append("🎯 Low transition probability - stable regime")

        # Risk-based recommendations
        if risk_assessment == "high":
            recommendations.append("🛑 High risk assessment - conservative positioning")
        elif risk_assessment == "low":
            recommendations.append("✅ Low risk assessment - normal positioning")

        return recommendations

    def _calculate_timeframe_confidence(
        self, avg_vpin: float, avg_timing: float, avg_iceberg: float, sample_count: int
    ) -> float:
        """Calculate confidence score for timeframe metrics"""
        # Base confidence from data quality
        data_confidence = min(
            sample_count / 50.0, 1.0
        )  # More samples = higher confidence

        # Signal quality confidence
        signal_confidence = np.mean(
            [1.0 - avg_vpin, avg_timing, avg_iceberg]  # Lower VPIN is better
        )

        # Combined confidence
        overall_confidence = data_confidence * 0.5 + signal_confidence * 0.5

        return max(0.1, min(1.0, overall_confidence))

    def _update_aggregated_metrics(self):
        """Update cached aggregated metrics"""
        for timeframe in self.history_sizes.keys():
            self.aggregated_metrics[timeframe] = self._calculate_timeframe_metrics(
                timeframe
            )

    def _get_empty_timeframe_metrics(self, timeframe_minutes: int) -> TimeframeMetrics:
        """Get empty timeframe metrics when insufficient data"""
        return TimeframeMetrics(
            timeframe_minutes=timeframe_minutes,
            avg_vpin=0.5,
            avg_trade_intensity=1.0,
            avg_iceberg_confidence=0.3,
            avg_timing_score=0.5,
            avg_market_impact=0.5,
            volatility_pct=0.0,
            trend_strength=0.0,
            momentum_score=0.0,
            sample_count=0,
            confidence_score=0.0,
        )

    def _get_fallback_signals(self) -> AggregatedSignals:
        """Get fallback signals when analysis fails"""
        empty_metrics = self._get_empty_timeframe_metrics(1)
        return AggregatedSignals(
            short_term=empty_metrics,
            medium_term=self._get_empty_timeframe_metrics(15),
            long_term=self._get_empty_timeframe_metrics(60),
            consensus_direction="neutral",
            consensus_strength=0.0,
            temporal_consistency=0.0,
            regime_transition_probability=0.5,
            optimal_entry_timeframe="medium_term",
            risk_assessment="medium",
            trading_recommendations=["⚠️ Multi-timeframe analysis unavailable"],
        )
