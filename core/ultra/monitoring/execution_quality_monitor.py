#!/usr/bin/env python3
"""
Real-Time Execution Quality Monitor
===================================

Monitors trading execution quality using L3 market microstructure signals.
Provides real-time feedback on slippage, timing, and market impact.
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
class ExecutionMetrics:
    """Real-time execution quality metrics"""

    symbol: str
    order_id: str
    expected_price: float
    actual_price: float
    order_size: float
    execution_time_ms: float
    slippage_bps: float  # Basis points
    market_impact_score: float
    timing_score: float
    liquidity_score: float
    vpin_at_execution: float
    trade_intensity_at_execution: float
    execution_quality_score: float  # 0-100
    execution_grade: str  # A+, A, B, C, D, F
    timestamp: float = field(default_factory=time.time)


@dataclass
class ExecutionSummary:
    """Aggregated execution quality summary"""

    total_executions: int = 0
    avg_slippage_bps: float = 0.0
    avg_execution_time_ms: float = 0.0
    avg_quality_score: float = 0.0
    grade_distribution: Dict[str, int] = field(default_factory=dict)
    worst_slippage_bps: float = 0.0
    best_slippage_bps: float = 999.0
    recent_quality_trend: List[float] = field(default_factory=list)
    l3_enhancement_effectiveness: float = 0.0


class ExecutionQualityMonitor:
    """Real-time execution quality monitoring with L3 analysis"""

    def __init__(self, history_size: int = 1000):
        """
        Initialize execution quality monitor

        Args:
            history_size: Number of executions to keep in memory
        """
        self.history_size = history_size
        self.execution_history: deque = deque(maxlen=history_size)
        self.symbol_metrics: Dict[str, deque] = {}
        self.l3_snapshots: Dict[str, L2ComboMetrics] = {}

        # Quality thresholds (basis points)
        self.EXCELLENT_SLIPPAGE = 5.0  # < 5 bps = A+
        self.GOOD_SLIPPAGE = 10.0  # < 10 bps = A
        self.ACCEPTABLE_SLIPPAGE = 20.0  # < 20 bps = B
        self.POOR_SLIPPAGE = 50.0  # < 50 bps = C
        self.TERRIBLE_SLIPPAGE = 100.0  # < 100 bps = D

    def record_execution(
        self,
        symbol: str,
        order_id: str,
        expected_price: float,
        actual_price: float,
        order_size: float,
        execution_start_time: float,
        l3_metrics: Optional[L2ComboMetrics] = None,
    ) -> ExecutionMetrics:
        """
        Record and analyze execution quality

        Args:
            symbol: Trading symbol
            order_id: Unique order identifier
            expected_price: Expected execution price
            actual_price: Actual execution price
            order_size: Order size in base currency
            execution_start_time: Order submission timestamp
            l3_metrics: L3 market metrics at execution time

        Returns:
            ExecutionMetrics with quality analysis
        """
        try:
            # Calculate basic metrics
            execution_time_ms = (time.time() - execution_start_time) * 1000
            slippage_bps = self._calculate_slippage_bps(expected_price, actual_price)

            # Get L3 metrics at execution time
            vpin_at_execution = (
                getattr(l3_metrics, "vpin_score", 0.5) if l3_metrics else 0.5
            )
            trade_intensity = (
                getattr(l3_metrics, "trade_intensity", 1.0) if l3_metrics else 1.0
            )
            market_impact = (
                getattr(l3_metrics, "market_impact_score", 0.5) if l3_metrics else 0.5
            )
            timing_score = (
                getattr(l3_metrics, "microstructure_timing_score", 0.5)
                if l3_metrics
                else 0.5
            )

            # Calculate liquidity score (inverse of market impact)
            liquidity_score = 1.0 - market_impact

            # Calculate execution quality score (0-100)
            quality_score = self._calculate_quality_score(
                slippage_bps,
                execution_time_ms,
                timing_score,
                liquidity_score,
                vpin_at_execution,
            )

            # Determine execution grade
            execution_grade = self._determine_execution_grade(
                slippage_bps, quality_score
            )

            # Create execution metrics
            metrics = ExecutionMetrics(
                symbol=symbol,
                order_id=order_id,
                expected_price=expected_price,
                actual_price=actual_price,
                order_size=order_size,
                execution_time_ms=execution_time_ms,
                slippage_bps=slippage_bps,
                market_impact_score=market_impact,
                timing_score=timing_score,
                liquidity_score=liquidity_score,
                vpin_at_execution=vpin_at_execution,
                trade_intensity_at_execution=trade_intensity,
                execution_quality_score=quality_score,
                execution_grade=execution_grade,
            )

            # Store in history
            self.execution_history.append(metrics)

            # Store symbol-specific metrics
            if symbol not in self.symbol_metrics:
                self.symbol_metrics[symbol] = deque(maxlen=self.history_size)
            self.symbol_metrics[symbol].append(metrics)

            # Store L3 snapshot for analysis
            if l3_metrics:
                self.l3_snapshots[symbol] = l3_metrics

            # Log execution quality
            logger.info(
                f"📊 Execution Quality: {symbol} {execution_grade} "
                f"(Slippage: {slippage_bps:.1f}bps, "
                f"Time: {execution_time_ms:.0f}ms, "
                f"Score: {quality_score:.1f})"
            )

            # Alert on poor execution
            if execution_grade in ["D", "F"]:
                logger.warning(
                    f"🚨 POOR EXECUTION: {symbol} {execution_grade} "
                    f"Slippage: {slippage_bps:.1f}bps, "
                    f"VPIN: {vpin_at_execution:.3f}"
                )

            return metrics

        except Exception as e:
            logger.error(f"❌ Execution quality recording failed: {e}")
            # Return fallback metrics
            return ExecutionMetrics(
                symbol=symbol,
                order_id=order_id,
                expected_price=expected_price,
                actual_price=actual_price,
                order_size=order_size,
                execution_time_ms=0,
                slippage_bps=999.0,
                market_impact_score=0.5,
                timing_score=0.5,
                liquidity_score=0.5,
                vpin_at_execution=0.5,
                trade_intensity_at_execution=1.0,
                execution_quality_score=0.0,
                execution_grade="F",
            )

    def _calculate_slippage_bps(
        self, expected_price: float, actual_price: float
    ) -> float:
        """Calculate slippage in basis points"""
        if expected_price <= 0:
            return 999.0

        price_diff = abs(actual_price - expected_price)
        slippage_pct = price_diff / expected_price
        return slippage_pct * 10000  # Convert to basis points

    def _calculate_quality_score(
        self,
        slippage_bps: float,
        execution_time_ms: float,
        timing_score: float,
        liquidity_score: float,
        vpin_score: float,
    ) -> float:
        """
        Calculate overall execution quality score (0-100)

        Weighting:
        - Slippage: 40%
        - Execution time: 20%
        - Timing: 20%
        - Liquidity: 15%
        - VPIN (informed trading): 5%
        """
        try:
            # Slippage score (lower is better)
            if slippage_bps <= self.EXCELLENT_SLIPPAGE:
                slippage_score = 100
            elif slippage_bps <= self.GOOD_SLIPPAGE:
                slippage_score = 90 - (slippage_bps - self.EXCELLENT_SLIPPAGE) * 2
            elif slippage_bps <= self.ACCEPTABLE_SLIPPAGE:
                slippage_score = 70 - (slippage_bps - self.GOOD_SLIPPAGE) * 1.5
            elif slippage_bps <= self.POOR_SLIPPAGE:
                slippage_score = 50 - (slippage_bps - self.ACCEPTABLE_SLIPPAGE) * 0.8
            elif slippage_bps <= self.TERRIBLE_SLIPPAGE:
                slippage_score = 30 - (slippage_bps - self.POOR_SLIPPAGE) * 0.3
            else:
                slippage_score = max(
                    0, 20 - (slippage_bps - self.TERRIBLE_SLIPPAGE) * 0.1
                )

            # Execution time score (lower is better)
            if execution_time_ms <= 100:
                time_score = 100
            elif execution_time_ms <= 500:
                time_score = 90 - (execution_time_ms - 100) * 0.05
            elif execution_time_ms <= 2000:
                time_score = 70 - (execution_time_ms - 500) * 0.02
            else:
                time_score = max(0, 50 - (execution_time_ms - 2000) * 0.01)

            # VPIN adjustment (high VPIN makes execution harder)
            vpenalty = vpin_score * 10  # Max 10 point penalty

            # Calculate weighted score
            quality_score = (
                slippage_score * 0.4
                + time_score * 0.2
                + timing_score * 100 * 0.2
                + liquidity_score * 100 * 0.15
                + (100 - vpenalty) * 0.05
            )

            return max(0, min(100, quality_score))

        except Exception as e:
            logger.error(f"❌ Quality score calculation failed: {e}")
            return 50.0  # Average fallback

    def _determine_execution_grade(
        self, slippage_bps: float, quality_score: float
    ) -> str:
        """Determine execution grade based on slippage and quality score"""
        if slippage_bps <= self.EXCELLENT_SLIPPAGE and quality_score >= 95:
            return "A+"
        elif slippage_bps <= self.GOOD_SLIPPAGE and quality_score >= 85:
            return "A"
        elif slippage_bps <= self.ACCEPTABLE_SLIPPAGE and quality_score >= 70:
            return "B"
        elif slippage_bps <= self.POOR_SLIPPAGE and quality_score >= 50:
            return "C"
        elif slippage_bps <= self.TERRIBLE_SLIPPAGE and quality_score >= 30:
            return "D"
        else:
            return "F"

    def get_execution_summary(
        self, symbol: Optional[str] = None, last_n: int = 100
    ) -> ExecutionSummary:
        """
        Get execution quality summary

        Args:
            symbol: Specific symbol to analyze (None for all symbols)
            last_n: Number of recent executions to analyze

        Returns:
            ExecutionSummary with aggregated metrics
        """
        try:
            # Get relevant executions
            if symbol:
                executions = list(self.symbol_metrics.get(symbol, []))
            else:
                executions = list(self.execution_history)

            if not executions:
                return ExecutionSummary()

            # Use last N executions
            executions = executions[-last_n:]

            # Calculate summary metrics
            total_executions = len(executions)
            avg_slippage_bps = np.mean([e.slippage_bps for e in executions])
            avg_execution_time_ms = np.mean([e.execution_time_ms for e in executions])
            avg_quality_score = np.mean([e.execution_quality_score for e in executions])

            worst_slippage = max([e.slippage_bps for e in executions])
            best_slippage = min([e.slippage_bps for e in executions])

            # Grade distribution
            grade_distribution = {}
            for execution in executions:
                grade = execution.execution_grade
                grade_distribution[grade] = grade_distribution.get(grade, 0) + 1

            # Recent quality trend (last 20 executions)
            recent_quality = [e.execution_quality_score for e in executions[-20:]]

            # L3 enhancement effectiveness
            l3_effectiveness = self._calculate_l3_effectiveness(executions)

            return ExecutionSummary(
                total_executions=total_executions,
                avg_slippage_bps=avg_slippage_bps,
                avg_execution_time_ms=avg_execution_time_ms,
                avg_quality_score=avg_quality_score,
                grade_distribution=grade_distribution,
                worst_slippage_bps=worst_slippage,
                best_slippage_bps=best_slippage,
                recent_quality_trend=recent_quality,
                l3_enhancement_effectiveness=l3_effectiveness,
            )

        except Exception as e:
            logger.error(f"❌ Execution summary calculation failed: {e}")
            return ExecutionSummary()

    def _calculate_l3_effectiveness(self, executions: List[ExecutionMetrics]) -> float:
        """Calculate how effective L3 enhancements are at improving execution"""
        try:
            # Compare executions with high L3 confidence vs low L3 confidence
            high_l3_executions = [
                e
                for e in executions
                if e.timing_score > 0.7 and e.liquidity_score > 0.7
            ]
            low_l3_executions = [
                e for e in executions if e.timing_score < 0.3 or e.liquidity_score < 0.3
            ]

            if not high_l3_executions or not low_l3_executions:
                return 0.5  # Neutral if insufficient data

            high_l3_avg_quality = np.mean(
                [e.execution_quality_score for e in high_l3_executions]
            )
            low_l3_avg_quality = np.mean(
                [e.execution_quality_score for e in low_l3_executions]
            )

            # Effectiveness is the quality difference normalized to 0-1
            effectiveness = (high_l3_avg_quality - low_l3_avg_quality) / 100
            return max(0, min(1, effectiveness + 0.5))  # Normalize to 0-1

        except Exception as e:
            logger.error(f"❌ L3 effectiveness calculation failed: {e}")
            return 0.5

    def get_execution_recommendations(self, symbol: Optional[str] = None) -> List[str]:
        """
        Get recommendations for improving execution quality

        Args:
            symbol: Specific symbol to analyze

        Returns:
            List of actionable recommendations
        """
        recommendations = []

        try:
            summary = self.get_execution_summary(symbol)

            if summary.total_executions < 10:
                recommendations.append(
                    "📊 Need more execution data for reliable analysis"
                )
                return recommendations

            # Slippage recommendations
            if summary.avg_slippage_bps > self.ACCEPTABLE_SLIPPAGE:
                recommendations.append(
                    f"⚠️ High average slippage ({summary.avg_slippage_bps:.1f}bps) - consider reducing order size or improving timing"
                )

            # Execution time recommendations
            if summary.avg_execution_time_ms > 1000:
                recommendations.append(
                    f"⏱️ Slow execution ({summary.avg_execution_time_ms:.0f}ms) - check network latency or exchange responsiveness"
                )

            # Quality grade recommendations
            poor_executions = summary.grade_distribution.get(
                "D", 0
            ) + summary.grade_distribution.get("F", 0)
            if poor_executions > summary.total_executions * 0.2:
                recommendations.append(
                    f"🚨 High rate of poor executions ({poor_executions}/{summary.total_executions}) - review execution strategy"
                )

            # L3 enhancement recommendations
            if summary.l3_enhancement_effectiveness < 0.3:
                recommendations.append(
                    "📈 L3 enhancements showing limited effectiveness - consider adjusting timing or liquidity thresholds"
                )
            elif summary.l3_enhancement_effectiveness > 0.7:
                recommendations.append(
                    "✅ L3 enhancements highly effective - consider increasing reliance on microstructure signals"
                )

            # VPIN-related recommendations
            recent_executions = list(self.execution_history)[-20:]
            high_vpin_executions = [
                e for e in recent_executions if e.vpin_at_execution > 0.7
            ]
            if len(high_vpin_executions) > len(recent_executions) * 0.5:
                recommendations.append(
                    "🎯 Many executions during high VPIN periods - consider waiting for lower informed trading periods"
                )

        except Exception as e:
            logger.error(f"❌ Execution recommendations failed: {e}")
            recommendations.append("❌ Error generating recommendations")

        return recommendations

    def should_adjust_execution_strategy(self, symbol: str) -> Tuple[bool, str, float]:
        """
        Determine if execution strategy should be adjusted based on recent performance

        Args:
            symbol: Trading symbol

        Returns:
            Tuple of (should_adjust, adjustment_reason, confidence)
        """
        try:
            recent_executions = list(self.symbol_metrics.get(symbol, []))[-10:]

            if len(recent_executions) < 5:
                return False, "insufficient_data", 0.0

            # Check for deteriorating performance
            recent_avg_quality = np.mean(
                [e.execution_quality_score for e in recent_executions]
            )
            recent_avg_slippage = np.mean([e.slippage_bps for e in recent_executions])

            # Calculate confidence in recommendation
            confidence = 0.0
            reasons = []

            if recent_avg_quality < 60:
                reasons.append("low_quality_score")
                confidence += 0.4

            if recent_avg_slippage > self.ACCEPTABLE_SLIPPAGE:
                reasons.append("high_slippage")
                confidence += 0.4

            # Check for trend deterioration
            if len(recent_executions) >= 5:
                quality_trend = np.polyfit(
                    range(len(recent_executions)),
                    [e.execution_quality_score for e in recent_executions],
                    1,
                )[0]
                if quality_trend < -2:  # Deteriorating trend
                    reasons.append("quality_deteriorating")
                    confidence += 0.2

            should_adjust = len(reasons) >= 2 or confidence > 0.6
            reason = ", ".join(reasons) if reasons else "none"

            return should_adjust, reason, min(confidence, 1.0)

        except Exception as e:
            logger.error(f"❌ Execution strategy adjustment check failed: {e}")
            return False, "error", 0.0
