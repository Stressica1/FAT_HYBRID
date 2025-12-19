#!/usr/bin/env python3
"""
Performance Attribution by L3 Signal Quality
============================================

Tracks and attributes trading performance to specific L3 market signals.
Provides insights into which microstructure signals drive profitability.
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
class TradePerformance:
    """Performance record for a single trade"""

    trade_id: str
    symbol: str
    entry_time: float
    exit_time: float
    entry_price: float
    exit_price: float
    position_size: float
    returns_pct: float
    duration_minutes: int
    profitability: bool

    # L3 signals at entry
    entry_vpin: float
    entry_timing: float
    entry_iceberg: float
    entry_intensity: float
    entry_l3_confidence: float

    # L3 signals at exit
    exit_vpin: float
    exit_timing: float
    exit_iceberg: float
    exit_intensity: float
    exit_l3_confidence: float

    timestamp: float = field(default_factory=time.time)


@dataclass
class SignalAttribution:
    """Attribution analysis for a specific L3 signal"""

    signal_name: str
    total_trades: int
    profitable_trades: int
    win_rate: float
    avg_returns_pct: float
    avg_duration_minutes: float
    signal_effectiveness: float  # 0-1
    correlation_with_returns: float  # -1 to 1
    sharpe_ratio: float
    max_drawdown_pct: float
    profit_factor: float  # Total profit / Total loss
    attribution_score: float  # Overall attribution score 0-100
    insights: List[str] = field(default_factory=list)


@dataclass
class AttributionSummary:
    """Summary of performance attribution analysis"""

    total_trades_analyzed: int
    overall_win_rate: float
    overall_avg_returns: float
    best_performing_signal: str
    worst_performing_signal: str
    signal_rankings: List[Tuple[str, float]]  # (signal, attribution_score)
    combined_signal_effectiveness: float
    optimal_signal_combination: List[str]
    trading_insights: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class L3PerformanceAttributor:
    """Advanced performance attribution using L3 market signals"""

    def __init__(self, history_size: int = 1000):
        """
        Initialize L3 performance attributor

        Args:
            history_size: Number of trades to keep in history
        """
        self.history_size = history_size
        self.trade_history: deque = deque(maxlen=history_size)
        self.signal_attributions: Dict[str, SignalAttribution] = {}

        # L3 signals to track
        self.tracked_signals = [
            "vpin_score",
            "microstructure_timing_score",
            "iceberg_confidence",
            "trade_intensity",
            "l3_enhanced_confidence",
            "market_impact_score",
            "trade_flow_imbalance",
        ]

        # Analysis parameters
        self.min_trades_for_analysis = 10
        self.high_effectiveness_threshold = 0.7
        self.low_effectiveness_threshold = 0.3

    def record_trade(
        self,
        trade_id: str,
        symbol: str,
        entry_time: float,
        exit_time: float,
        entry_price: float,
        exit_price: float,
        position_size: float,
        entry_l3_metrics: L2ComboMetrics,
        exit_l3_metrics: L2ComboMetrics = None,
    ) -> TradePerformance:
        """
        Record trade performance with L3 signal attribution

        Args:
            trade_id: Unique trade identifier
            symbol: Trading symbol
            entry_time: Trade entry timestamp
            exit_time: Trade exit timestamp
            entry_price: Entry price
            exit_price: Exit price
            position_size: Position size
            entry_l3_metrics: L3 metrics at entry
            exit_l3_metrics: L3 metrics at exit

        Returns:
            TradePerformance record
        """
        try:
            # Calculate trade metrics
            returns_pct = ((exit_price - entry_price) / entry_price) * 100
            duration_minutes = int((exit_time - entry_time) / 60)
            profitability = returns_pct > 0

            # Extract L3 signals at entry
            entry_vpin = getattr(entry_l3_metrics, "vpin_score", 0.5)
            entry_timing = getattr(entry_l3_metrics, "microstructure_timing_score", 0.5)
            entry_iceberg = getattr(entry_l3_metrics, "iceberg_confidence", 0.3)
            entry_intensity = getattr(entry_l3_metrics, "trade_intensity", 1.0)
            entry_l3_confidence = getattr(
                entry_l3_metrics, "l3_enhanced_confidence", 0.5
            )

            # Extract L3 signals at exit (use entry metrics if exit not provided)
            if exit_l3_metrics:
                exit_vpin = getattr(exit_l3_metrics, "vpin_score", 0.5)
                exit_timing = getattr(
                    exit_l3_metrics, "microstructure_timing_score", 0.5
                )
                exit_iceberg = getattr(exit_l3_metrics, "iceberg_confidence", 0.3)
                exit_intensity = getattr(exit_l3_metrics, "trade_intensity", 1.0)
                exit_l3_confidence = getattr(
                    exit_l3_metrics, "l3_enhanced_confidence", 0.5
                )
            else:
                exit_vpin = entry_vpin
                exit_timing = entry_timing
                exit_iceberg = entry_iceberg
                exit_intensity = entry_intensity
                exit_l3_confidence = entry_l3_confidence

            # Create trade performance record
            performance = TradePerformance(
                trade_id=trade_id,
                symbol=symbol,
                entry_time=entry_time,
                exit_time=exit_time,
                entry_price=entry_price,
                exit_price=exit_price,
                position_size=position_size,
                returns_pct=returns_pct,
                duration_minutes=duration_minutes,
                profitability=profitability,
                entry_vpin=entry_vpin,
                entry_timing=entry_timing,
                entry_iceberg=entry_iceberg,
                entry_intensity=entry_intensity,
                entry_l3_confidence=entry_l3_confidence,
                exit_vpin=exit_vpin,
                exit_timing=exit_timing,
                exit_iceberg=exit_iceberg,
                exit_intensity=exit_intensity,
                exit_l3_confidence=exit_l3_confidence,
            )

            # Store in history
            self.trade_history.append(performance)

            # Update signal attributions
            self._update_signal_attributions()

            # Log trade performance
            if profitability:
                logger.info(
                    f"✅ TRADE PROFIT: {symbol} +{returns_pct:.2f}% "
                    f"(L3 Confidence: {entry_l3_confidence:.3f}, "
                    f"Timing: {entry_timing:.3f})"
                )
            else:
                logger.warning(
                    f"❌ TRADE LOSS: {symbol} {returns_pct:.2f}% "
                    f"(VPIN: {entry_vpin:.3f}, "
                    f"Intensity: {entry_intensity:.2f})"
                )

            return performance

        except Exception as e:
            logger.error(f"❌ Failed to record trade performance: {e}")
            return None

    def analyze_performance_attribution(self) -> AttributionSummary:
        """
        Analyze performance attribution across all L3 signals

        Returns:
            AttributionSummary with comprehensive analysis
        """
        try:
            if len(self.trade_history) < self.min_trades_for_analysis:
                return self._get_insufficient_data_summary()

            # Calculate overall metrics
            all_trades = list(self.trade_history)
            total_trades = len(all_trades)
            profitable_trades = sum(1 for t in all_trades if t.profitability)
            overall_win_rate = profitable_trades / total_trades
            overall_avg_returns = np.mean([t.returns_pct for t in all_trades])

            # Analyze each signal
            signal_scores = []
            for signal in self.tracked_signals:
                attribution = self._analyze_signal_attribution(signal)
                self.signal_attributions[signal] = attribution
                signal_scores.append((signal, attribution.attribution_score))

            # Sort signals by attribution score
            signal_scores.sort(key=lambda x: x[1], reverse=True)

            # Get best and worst performing signals
            best_signal = signal_scores[0][0] if signal_scores else "none"
            worst_signal = signal_scores[-1][0] if signal_scores else "none"

            # Calculate combined signal effectiveness
            combined_effectiveness = self._calculate_combined_effectiveness()

            # Find optimal signal combination
            optimal_combination = self._find_optimal_signal_combination()

            # Generate insights and recommendations
            insights = self._generate_trading_insights(signal_scores, all_trades)
            recommendations = self._generate_recommendations(
                signal_scores, overall_win_rate
            )

            # Create attribution summary
            summary = AttributionSummary(
                total_trades_analyzed=total_trades,
                overall_win_rate=overall_win_rate,
                overall_avg_returns=overall_avg_returns,
                best_performing_signal=best_signal,
                worst_performing_signal=worst_signal,
                signal_rankings=signal_scores,
                combined_signal_effectiveness=combined_effectiveness,
                optimal_signal_combination=optimal_combination,
                trading_insights=insights,
                recommendations=recommendations,
            )

            logger.info(
                f"📊 PERFORMANCE ATTRIBUTION: {total_trades} trades, "
                f"win rate: {overall_win_rate:.3f}, "
                f"best signal: {best_signal}"
            )

            return summary

        except Exception as e:
            logger.error(f"❌ Performance attribution analysis failed: {e}")
            return self._get_error_summary()

    def _analyze_signal_attribution(self, signal_name: str) -> SignalAttribution:
        """Analyze attribution for a specific L3 signal"""
        try:
            all_trades = list(self.trade_history)

            # Get signal values for all trades
            signal_values = []
            returns = []

            for trade in all_trades:
                signal_value = getattr(trade, f"entry_{signal_name}", None)
                if signal_value is not None:
                    signal_values.append(signal_value)
                    returns.append(trade.returns_pct)

            if len(signal_values) < self.min_trades_for_analysis:
                return self._get_empty_signal_attribution(signal_name)

            # Calculate basic metrics
            profitable_trades = sum(1 for r in returns if r > 0)
            total_trades = len(returns)
            win_rate = profitable_trades / total_trades
            avg_returns = np.mean(returns)
            avg_duration = np.mean([t.duration_minutes for t in all_trades])

            # Calculate signal effectiveness (correlation with returns)
            signal_effectiveness = self._calculate_signal_effectiveness(
                signal_values, returns
            )
            correlation_with_returns = (
                np.corrcoef(signal_values, returns)[0, 1]
                if len(signal_values) > 1
                else 0.0
            )

            # Calculate Sharpe ratio
            if np.std(returns) > 0:
                sharpe_ratio = avg_returns / np.std(returns)
            else:
                sharpe_ratio = 0.0

            # Calculate max drawdown
            cumulative_returns = np.cumsum(returns)
            peak = np.maximum.accumulate(cumulative_returns)
            drawdown = (peak - cumulative_returns) / peak
            max_drawdown = np.max(drawdown) if len(drawdown) > 0 else 0.0

            # Calculate profit factor
            profits = [r for r in returns if r > 0]
            losses = [abs(r) for r in returns if r < 0]
            profit_factor = sum(profits) / sum(losses) if losses else float("inf")

            # Calculate attribution score
            attribution_score = self._calculate_attribution_score(
                win_rate, signal_effectiveness, sharpe_ratio, profit_factor
            )

            # Generate insights
            insights = self._generate_signal_insights(
                signal_name, signal_effectiveness, win_rate, correlation_with_returns
            )

            return SignalAttribution(
                signal_name=signal_name,
                total_trades=total_trades,
                profitable_trades=profitable_trades,
                win_rate=win_rate,
                avg_returns_pct=avg_returns,
                avg_duration_minutes=avg_duration,
                signal_effectiveness=signal_effectiveness,
                correlation_with_returns=correlation_with_returns,
                sharpe_ratio=sharpe_ratio,
                max_drawdown_pct=max_drawdown,
                profit_factor=profit_factor,
                attribution_score=attribution_score,
                insights=insights,
            )

        except Exception as e:
            logger.error(
                f"❌ Signal attribution analysis failed for {signal_name}: {e}"
            )
            return self._get_empty_signal_attribution(signal_name)

    def _calculate_signal_effectiveness(
        self, signal_values: List[float], returns: List[float]
    ) -> float:
        """Calculate how effective a signal is at predicting returns"""
        try:
            if len(signal_values) < 10:
                return 0.5

            # Calculate correlation between signal and returns
            correlation = np.corrcoef(signal_values, returns)[0, 1]
            if np.isnan(correlation):
                correlation = 0.0

            # Calculate directional accuracy
            signal_median = np.median(signal_values)
            high_signal_returns = [
                r for s, r in zip(signal_values, returns) if s > signal_median
            ]
            low_signal_returns = [
                r for s, r in zip(signal_values, returns) if s <= signal_median
            ]

            if high_signal_returns and low_signal_returns:
                high_avg = np.mean(high_signal_returns)
                low_avg = np.mean(low_signal_returns)
                directional_accuracy = (high_avg - low_avg) / abs(
                    high_avg - low_avg + 0.001
                )
            else:
                directional_accuracy = 0.0

            # Combine correlation and directional accuracy
            effectiveness = abs(correlation) * 0.6 + abs(directional_accuracy) * 0.4
            return max(0.0, min(1.0, effectiveness))

        except Exception:
            return 0.5

    def _calculate_attribution_score(
        self,
        win_rate: float,
        effectiveness: float,
        sharpe_ratio: float,
        profit_factor: float,
    ) -> float:
        """Calculate overall attribution score for a signal"""
        try:
            # Normalize components to 0-1 scale
            win_rate_score = win_rate
            effectiveness_score = effectiveness
            sharpe_score = max(
                0, min(1, (sharpe_ratio + 2) / 4)
            )  # Normalize Sharpe to 0-1
            profit_factor_score = (
                min(1, profit_factor / 3) if profit_factor != float("inf") else 1.0
            )

            # Weighted combination
            attribution_score = (
                win_rate_score * 0.3
                + effectiveness_score * 0.3
                + sharpe_score * 0.2
                + profit_factor_score * 0.2
            ) * 100

            return max(0, min(100, attribution_score))

        except Exception:
            return 50.0

    def _generate_signal_insights(
        self,
        signal_name: str,
        effectiveness: float,
        win_rate: float,
        correlation: float,
    ) -> List[str]:
        """Generate insights for a specific signal"""
        insights = []

        if effectiveness > self.high_effectiveness_threshold:
            insights.append(
                f"🎯 {signal_name} is highly effective ({effectiveness:.3f})"
            )
        elif effectiveness < self.low_effectiveness_threshold:
            insights.append(
                f"⚠️ {signal_name} shows low effectiveness ({effectiveness:.3f})"
            )

        if win_rate > 0.6:
            insights.append(
                f"✅ High win rate when {signal_name} is strong ({win_rate:.3f})"
            )
        elif win_rate < 0.4:
            insights.append(
                f"❌ Low win rate when {signal_name} is strong ({win_rate:.3f})"
            )

        if abs(correlation) > 0.3:
            direction = "positive" if correlation > 0 else "negative"
            insights.append(
                f"📊 Strong {direction} correlation with returns ({correlation:.3f})"
            )

        return insights

    def _calculate_combined_effectiveness(self) -> float:
        """Calculate effectiveness of combining multiple signals"""
        try:
            if len(self.signal_attributions) < 2:
                return 0.5

            # Average effectiveness of top 3 signals
            top_signals = sorted(
                self.signal_attributions.values(),
                key=lambda x: x.signal_effectiveness,
                reverse=True,
            )[:3]

            combined_effectiveness = np.mean(
                [s.signal_effectiveness for s in top_signals]
            )
            return max(0.0, min(1.0, combined_effectiveness))

        except Exception:
            return 0.5

    def _find_optimal_signal_combination(self) -> List[str]:
        """Find optimal combination of signals for trading"""
        try:
            if len(self.signal_attributions) < 2:
                return []

            # Sort signals by effectiveness
            sorted_signals = sorted(
                self.signal_attributions.items(),
                key=lambda x: x[1].signal_effectiveness,
                reverse=True,
            )

            # Return top 3 most effective signals
            return [signal[0] for signal in sorted_signals[:3]]

        except Exception:
            return []

    def _generate_trading_insights(
        self, signal_scores: List[Tuple[str, float]], all_trades: List[TradePerformance]
    ) -> List[str]:
        """Generate overall trading insights"""
        insights = []

        if not signal_scores:
            return ["Insufficient data for insights"]

        # Best performing signal insights
        best_signal, best_score = signal_scores[0]
        if best_score > 70:
            insights.append(f"🏆 {best_signal} is your strongest predictive signal")

        # Signal distribution insights
        high_performers = [s for s, score in signal_scores if score > 60]
        if len(high_performers) > 3:
            insights.append(
                f"📈 Multiple strong signals: {', '.join(high_performers[:3])}"
            )
        elif len(high_performers) == 0:
            insights.append("⚠️ No signals showing strong effectiveness")

        # Duration insights
        avg_duration = np.mean([t.duration_minutes for t in all_trades])
        if avg_duration > 120:
            insights.append(
                "⏰ Trades tend to be long-duration - consider shorter holding periods"
            )
        elif avg_duration < 30:
            insights.append("⚡ Quick trading style - ensure execution quality is high")

        return insights

    def _generate_recommendations(
        self, signal_scores: List[Tuple[str, float]], overall_win_rate: float
    ) -> List[str]:
        """Generate trading recommendations based on attribution analysis"""
        recommendations = []

        if overall_win_rate < 0.4:
            recommendations.append(
                "📉 Low win rate - consider refining entry criteria or reducing position sizes"
            )
        elif overall_win_rate > 0.6:
            recommendations.append(
                "📈 High win rate - consider increasing position sizes on high-confidence signals"
            )

        if signal_scores:
            best_signal, best_score = signal_scores[0]
            if best_score > 70:
                recommendations.append(
                    f"🎯 Prioritize {best_signal} as primary entry filter"
                )

            worst_signal, worst_score = signal_scores[-1]
            if worst_score < 30:
                recommendations.append(
                    f"❌ Consider ignoring {worst_signal} as it's not predictive"
                )

        recommendations.append(
            "📊 Continue tracking L3 signals to refine attribution analysis"
        )

        return recommendations

    def _update_signal_attributions(self):
        """Update signal attributions with new trade data"""
        # This would be called periodically to update cached attributions
        pass

    def _get_empty_signal_attribution(self, signal_name: str) -> SignalAttribution:
        """Get empty signal attribution when insufficient data"""
        return SignalAttribution(
            signal_name=signal_name,
            total_trades=0,
            profitable_trades=0,
            win_rate=0.0,
            avg_returns_pct=0.0,
            avg_duration_minutes=0.0,
            signal_effectiveness=0.0,
            correlation_with_returns=0.0,
            sharpe_ratio=0.0,
            max_drawdown_pct=0.0,
            profit_factor=0.0,
            attribution_score=0.0,
            insights=["Insufficient data for analysis"],
        )

    def _get_insufficient_data_summary(self) -> AttributionSummary:
        """Get summary when insufficient trade data"""
        return AttributionSummary(
            total_trades_analyzed=len(self.trade_history),
            overall_win_rate=0.0,
            overall_avg_returns=0.0,
            best_performing_signal="none",
            worst_performing_signal="none",
            signal_rankings=[],
            combined_signal_effectiveness=0.0,
            optimal_signal_combination=[],
            trading_insights=[
                f"Need at least {self.min_trades_for_analysis} trades for analysis"
            ],
            recommendations=["Continue trading to gather performance data"],
        )

    def _get_error_summary(self) -> AttributionSummary:
        """Get summary when analysis fails"""
        return AttributionSummary(
            total_trades_analyzed=0,
            overall_win_rate=0.0,
            overall_avg_returns=0.0,
            best_performing_signal="error",
            worst_performing_signal="error",
            signal_rankings=[],
            combined_signal_effectiveness=0.0,
            optimal_signal_combination=[],
            trading_insights=["Error in attribution analysis"],
            recommendations=["Check data quality and try again"],
        )
