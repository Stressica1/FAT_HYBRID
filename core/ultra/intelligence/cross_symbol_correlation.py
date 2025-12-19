#!/usr/bin/env python3
"""
Cross-Symbol Correlation Analyzer
================================

Analyzes correlation between symbols using L3 trade flow and microstructure data.
Identifies market-wide patterns and arbitrage opportunities.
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
class SymbolMetrics:
    """Metrics for a single symbol"""

    symbol: str
    vpin_score: float
    trade_intensity: float
    trade_flow_imbalance: float
    iceberg_confidence: float
    timing_score: float
    composite_score: float
    timestamp: float = field(default_factory=time.time)


@dataclass
class CorrelationSignals:
    """Cross-symbol correlation analysis signals"""

    symbol_pair: Tuple[str, str]
    correlation_coefficient: float  # -1 to 1
    correlation_strength: str  # strong, moderate, weak, none
    vpin_correlation: float
    intensity_correlation: float
    flow_correlation: float
    timing_correlation: float
    lead_lag_relationship: str  # symbol1_leads, symbol2_leads, no_clear_lead
    lead_lag_strength: float  # 0-1
    arbitrage_opportunity: bool
    divergence_score: float  # 0-1
    market_wide_sync: float  # 0-1
    confidence_score: float  # 0-1
    trading_implications: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


@dataclass
class MarketCorrelationSummary:
    """Summary of market-wide correlation patterns"""

    total_pairs_analyzed: int
    average_correlation: float
    highly_correlated_pairs: List[Tuple[str, str, float]]
    market_sync_level: float  # 0-1
    sector_correlations: Dict[str, float]
    correlation_trend: str  # increasing, decreasing, stable
    risk_concentration: float  # 0-1
    diversification_opportunities: List[str]
    timestamp: float = field(default_factory=time.time)


class CrossSymbolCorrelationAnalyzer:
    """Advanced cross-symbol correlation analysis using L3 data"""

    def __init__(self, history_size: int = 500, correlation_window: int = 50):
        """
        Initialize cross-symbol correlation analyzer

        Args:
            history_size: Number of data points to keep per symbol
            correlation_window: Window size for correlation calculations
        """
        self.history_size = history_size
        self.correlation_window = correlation_window

        # Data storage
        self.symbol_data: Dict[str, deque] = {}
        self.correlation_cache: Dict[Tuple[str, str], CorrelationSignals] = {}
        self.last_analysis_time: float = 0

        # Analysis parameters
        self.min_samples_for_correlation = 20
        self.strong_correlation_threshold = 0.7
        self.moderate_correlation_threshold = 0.4
        self.divergence_threshold = 0.3
        self.analysis_interval_seconds = 60  # Analyze every minute

    def add_symbol_metrics(self, symbol: str, l3_metrics: L2ComboMetrics):
        """
        Add L3 metrics for a symbol to correlation analysis

        Args:
            symbol: Trading symbol
            l3_metrics: Current L2ComboMetrics
        """
        try:
            # Initialize symbol data if needed
            if symbol not in self.symbol_data:
                self.symbol_data[symbol] = deque(maxlen=self.history_size)

            # Create symbol metrics
            metrics = SymbolMetrics(
                symbol=symbol,
                vpin_score=getattr(l3_metrics, "vpin_score", 0.5),
                trade_intensity=getattr(l3_metrics, "trade_intensity", 1.0),
                trade_flow_imbalance=getattr(l3_metrics, "trade_flow_imbalance", 0.0),
                iceberg_confidence=getattr(l3_metrics, "iceberg_confidence", 0.3),
                timing_score=getattr(l3_metrics, "microstructure_timing_score", 0.5),
                composite_score=getattr(l3_metrics, "composite_score", 0.5),
            )

            # Add to history
            self.symbol_data[symbol].append(metrics)

        except Exception as e:
            logger.error(f"❌ Failed to add metrics for {symbol}: {e}")

    def analyze_correlations(
        self, force_update: bool = False
    ) -> MarketCorrelationSummary:
        """
        Analyze correlations between all symbol pairs

        Args:
            force_update: Force analysis regardless of timing

        Returns:
            MarketCorrelationSummary with comprehensive analysis
        """
        try:
            current_time = time.time()

            # Check analysis interval
            if (
                not force_update
                and (current_time - self.last_analysis_time)
                < self.analysis_interval_seconds
            ):
                return self._get_cached_summary()

            symbols = list(self.symbol_data.keys())
            if len(symbols) < 2:
                return self._get_empty_summary()

            # Analyze all symbol pairs
            correlations = []
            highly_correlated = []

            for i in range(len(symbols)):
                for j in range(i + 1, len(symbols)):
                    symbol1, symbol2 = symbols[i], symbols[j]

                    correlation_signals = self._calculate_pair_correlation(
                        symbol1, symbol2
                    )
                    correlations.append(correlation_signals)

                    # Cache correlation
                    self.correlation_cache[(symbol1, symbol2)] = correlation_signals

                    # Track highly correlated pairs
                    if (
                        abs(correlation_signals.correlation_coefficient)
                        > self.strong_correlation_threshold
                    ):
                        highly_correlated.append(
                            (
                                symbol1,
                                symbol2,
                                correlation_signals.correlation_coefficient,
                            )
                        )

            # Calculate market-wide metrics
            avg_correlation = (
                np.mean([c.correlation_coefficient for c in correlations])
                if correlations
                else 0.0
            )
            market_sync = self._calculate_market_sync(correlations)
            correlation_trend = self._calculate_correlation_trend()
            risk_concentration = self._calculate_risk_concentration(correlations)

            # Generate diversification opportunities
            diversification_opps = self._identify_diversification_opportunities(
                correlations
            )

            # Create summary
            summary = MarketCorrelationSummary(
                total_pairs_analyzed=len(correlations),
                average_correlation=avg_correlation,
                highly_correlated_pairs=highly_correlated,
                market_sync_level=market_sync,
                sector_correlations={},  # Could be enhanced with sector data
                correlation_trend=correlation_trend,
                risk_concentration=risk_concentration,
                diversification_opportunities=diversification_opps,
            )

            self.last_analysis_time = current_time

            logger.info(
                f"🔗 CORRELATION ANALYSIS: {len(symbols)} symbols, "
                f"{len(correlations)} pairs, avg correlation: {avg_correlation:.3f}"
            )

            return summary

        except Exception as e:
            logger.error(f"❌ Correlation analysis failed: {e}")
            return self._get_empty_summary()

    def get_correlation_signals(self, symbol1: str, symbol2: str) -> CorrelationSignals:
        """
        Get correlation analysis for a specific symbol pair

        Args:
            symbol1: First symbol
            symbol2: Second symbol

        Returns:
            CorrelationSignals for the pair
        """
        try:
            # Check cache first
            if (symbol1, symbol2) in self.correlation_cache:
                return self.correlation_cache[(symbol1, symbol2)]

            # Calculate correlation if not cached
            if symbol1 in self.symbol_data and symbol2 in self.symbol_data:
                return self._calculate_pair_correlation(symbol1, symbol2)
            else:
                return self._get_empty_correlation_signals(symbol1, symbol2)

        except Exception as e:
            logger.error(
                f"❌ Failed to get correlation signals for {symbol1}-{symbol2}: {e}"
            )
            return self._get_empty_correlation_signals(symbol1, symbol2)

    def _calculate_pair_correlation(
        self, symbol1: str, symbol2: str
    ) -> CorrelationSignals:
        """Calculate correlation analysis for a symbol pair"""
        try:
            data1 = list(self.symbol_data[symbol1])
            data2 = list(self.symbol_data[symbol2])

            if (
                len(data1) < self.min_samples_for_correlation
                or len(data2) < self.min_samples_for_correlation
            ):
                return self._get_empty_correlation_signals(symbol1, symbol2)

            # Align data by timestamp (use recent common window)
            min_length = min(len(data1), len(data2), self.correlation_window)
            recent_data1 = data1[-min_length:]
            recent_data2 = data2[-min_length:]

            # Extract time series data
            vpin_series1 = [m.vpin_score for m in recent_data1]
            vpin_series2 = [m.vpin_score for m in recent_data2]

            intensity_series1 = [m.trade_intensity for m in recent_data1]
            intensity_series2 = [m.trade_intensity for m in recent_data2]

            flow_series1 = [m.trade_flow_imbalance for m in recent_data1]
            flow_series2 = [m.trade_flow_imbalance for m in recent_data2]

            timing_series1 = [m.timing_score for m in recent_data1]
            timing_series2 = [m.timing_score for m in recent_data2]

            composite_series1 = [m.composite_score for m in recent_data1]
            composite_series2 = [m.composite_score for m in recent_data2]

            # Calculate correlations
            vpin_corr = self._safe_correlation(vpin_series1, vpin_series2)
            intensity_corr = self._safe_correlation(
                intensity_series1, intensity_series2
            )
            flow_corr = self._safe_correlation(flow_series1, flow_series2)
            timing_corr = self._safe_correlation(timing_series1, timing_series2)
            composite_corr = self._safe_correlation(
                composite_series1, composite_series2
            )

            # Determine correlation strength
            correlation_strength = self._determine_correlation_strength(composite_corr)

            # Calculate lead-lag relationship
            lead_lag, lead_strength = self._calculate_lead_lag(
                composite_series1, composite_series2
            )

            # Identify arbitrage opportunities
            arbitrage_opp = self._identify_arbitrage_opportunity(
                composite_series1, composite_series2, composite_corr
            )

            # Calculate divergence score
            divergence_score = self._calculate_divergence_score(
                recent_data1, recent_data2, composite_corr
            )

            # Calculate market-wide sync
            market_sync = self._calculate_pair_sync(
                vpin_corr, intensity_corr, flow_corr, timing_corr
            )

            # Calculate confidence score
            confidence_score = self._calculate_correlation_confidence(
                composite_corr, min_length, vpin_corr, intensity_corr
            )

            # Generate trading implications
            implications = self._generate_trading_implications(
                composite_corr,
                correlation_strength,
                lead_lag,
                arbitrage_opp,
                divergence_score,
            )

            return CorrelationSignals(
                symbol_pair=(symbol1, symbol2),
                correlation_coefficient=composite_corr,
                correlation_strength=correlation_strength,
                vpin_correlation=vpin_corr,
                intensity_correlation=intensity_corr,
                flow_correlation=flow_corr,
                timing_correlation=timing_corr,
                lead_lag_relationship=lead_lag,
                lead_lag_strength=lead_strength,
                arbitrage_opportunity=arbitrage_opp,
                divergence_score=divergence_score,
                market_wide_sync=market_sync,
                confidence_score=confidence_score,
                trading_implications=implications,
            )

        except Exception as e:
            logger.error(
                f"❌ Pair correlation calculation failed for {symbol1}-{symbol2}: {e}"
            )
            return self._get_empty_correlation_signals(symbol1, symbol2)

    def _safe_correlation(self, series1: List[float], series2: List[float]) -> float:
        """Calculate correlation with error handling"""
        try:
            if len(series1) < 2 or len(series2) < 2:
                return 0.0

            # Check for constant series
            if np.std(series1) == 0 or np.std(series2) == 0:
                return 0.0

            correlation = np.corrcoef(series1, series2)[0, 1]
            return 0.0 if np.isnan(correlation) else correlation

        except Exception:
            return 0.0

    def _determine_correlation_strength(self, correlation: float) -> str:
        """Determine correlation strength category"""
        abs_corr = abs(correlation)

        if abs_corr > self.strong_correlation_threshold:
            return "strong"
        elif abs_corr > self.moderate_correlation_threshold:
            return "moderate"
        elif abs_corr > 0.1:
            return "weak"
        else:
            return "none"

    def _calculate_lead_lag(
        self, series1: List[float], series2: List[float]
    ) -> Tuple[str, float]:
        """Calculate lead-lag relationship between series"""
        try:
            if len(series1) < 10 or len(series2) < 10:
                return "no_clear_lead", 0.0

            # Calculate cross-correlation for different lags
            max_lag = min(5, len(series1) // 4)  # Up to 5 periods lag

            best_correlation = 0.0
            best_lag = 0

            for lag in range(-max_lag, max_lag + 1):
                if lag == 0:
                    corr = self._safe_correlation(series1, series2)
                elif lag > 0:
                    # series1 leads series2
                    corr = self._safe_correlation(series1[:-lag], series2[lag:])
                else:
                    # series2 leads series1
                    corr = self._safe_correlation(series1[abs(lag) :], series2[:lag])

                if abs(corr) > abs(best_correlation):
                    best_correlation = corr
                    best_lag = lag

            # Determine lead-lag relationship
            if best_lag > 1:
                lead_relationship = f"{series1}_leads"
                lead_strength = min(abs(best_lag) / 5.0, 1.0)
            elif best_lag < -1:
                lead_relationship = f"{series2}_leads"
                lead_strength = min(abs(best_lag) / 5.0, 1.0)
            else:
                lead_relationship = "no_clear_lead"
                lead_strength = 0.0

            return lead_relationship, lead_strength

        except Exception as e:
            logger.error(f"❌ Lead-lag calculation failed: {e}")
            return "no_clear_lead", 0.0

    def _identify_arbitrage_opportunity(
        self, series1: List[float], series2: List[float], correlation: float
    ) -> bool:
        """Identify potential arbitrage opportunities"""
        try:
            # Look for temporary divergences in normally correlated assets
            if abs(correlation) < self.moderate_correlation_threshold:
                return False  # Not correlated enough for arbitrage

            # Check recent divergence
            if len(series1) < 5 or len(series2) < 5:
                return False

            recent_diff = abs(series1[-1] - series2[-1])
            avg_diff = np.mean(
                [abs(s1 - s2) for s1, s2 in zip(series1[-10:], series2[-10:])]
            )

            # Arbitrage opportunity if recent divergence is significantly higher than average
            if avg_diff > 0 and recent_diff > avg_diff * 1.5:
                return True

            return False

        except Exception:
            return False

    def _calculate_divergence_score(
        self, data1: List[SymbolMetrics], data2: List[SymbolMetrics], correlation: float
    ) -> float:
        """Calculate current divergence score between symbols"""
        try:
            if len(data1) == 0 or len(data2) == 0:
                return 0.0

            # Current divergence in composite scores
            current_diff = abs(data1[-1].composite_score - data2[-1].composite_score)

            # Historical average divergence
            historical_diffs = [
                abs(m1.composite_score - m2.composite_score)
                for m1, m2 in zip(data1[-20:], data2[-20:])
            ]

            if historical_diffs:
                avg_historical_diff = np.mean(historical_diffs)
                if avg_historical_diff > 0:
                    divergence_score = (
                        min(current_diff / avg_historical_diff, 2.0) / 2.0
                    )
                else:
                    divergence_score = 0.0
            else:
                divergence_score = 0.0

            return max(0.0, min(1.0, divergence_score))

        except Exception:
            return 0.0

    def _calculate_pair_sync(
        self,
        vpin_corr: float,
        intensity_corr: float,
        flow_corr: float,
        timing_corr: float,
    ) -> float:
        """Calculate how synchronized symbols are across all metrics"""
        correlations = [vpin_corr, intensity_corr, flow_corr, timing_corr]
        avg_sync = np.mean([abs(c) for c in correlations])
        return max(0.0, min(1.0, avg_sync))

    def _calculate_correlation_confidence(
        self,
        correlation: float,
        sample_size: int,
        vpin_corr: float,
        intensity_corr: float,
    ) -> float:
        """Calculate confidence in correlation analysis"""
        # Sample size confidence
        size_confidence = min(sample_size / 50.0, 1.0)

        # Correlation strength confidence
        strength_confidence = abs(correlation)

        # Cross-validation confidence (agreement between different metrics)
        metric_agreement = 1.0 - np.std(
            [abs(correlation), abs(vpin_corr), abs(intensity_corr)]
        )

        # Combined confidence
        overall_confidence = (
            size_confidence * 0.4 + strength_confidence * 0.4 + metric_agreement * 0.2
        )

        return max(0.1, min(1.0, overall_confidence))

    def _generate_trading_implications(
        self,
        correlation: float,
        strength: str,
        lead_lag: str,
        arbitrage: bool,
        divergence: float,
    ) -> List[str]:
        """Generate trading implications based on correlation analysis"""
        implications = []

        # Correlation strength implications
        if strength == "strong":
            if correlation > 0:
                implications.append(
                    "📈 Strong positive correlation - consider pairs trading"
                )
            else:
                implications.append(
                    "📉 Strong negative correlation - hedge opportunities"
                )
        elif strength == "weak" or strength == "none":
            implications.append("🔄 Weak correlation - good diversification potential")

        # Lead-lag implications
        if "leads" in lead_lag:
            implications.append(
                f"⚡ Lead-lag relationship detected - predictive trading opportunities"
            )

        # Arbitrage implications
        if arbitrage:
            implications.append(
                "💰 Arbitrage opportunity detected - temporary mispricing"
            )

        # Divergence implications
        if divergence > self.divergence_threshold:
            implications.append(
                "⚠️ High divergence - potential mean reversion opportunity"
            )

        return implications

    def _calculate_market_sync(self, correlations: List[CorrelationSignals]) -> float:
        """Calculate overall market synchronization level"""
        if not correlations:
            return 0.0

        sync_scores = [c.market_wide_sync for c in correlations]
        return np.mean(sync_scores)

    def _calculate_correlation_trend(self) -> str:
        """Calculate trend in correlations over time"""
        # This would require historical correlation data - simplified for now
        return "stable"

    def _calculate_risk_concentration(
        self, correlations: List[CorrelationSignals]
    ) -> float:
        """Calculate risk concentration (how correlated everything is)"""
        if not correlations:
            return 0.0

        # High average correlation = high risk concentration
        avg_correlation = np.mean(
            [abs(c.correlation_coefficient) for c in correlations]
        )
        return max(0.0, min(1.0, avg_correlation))

    def _identify_diversification_opportunities(
        self, correlations: List[CorrelationSignals]
    ) -> List[str]:
        """Identify symbols with low correlation (good for diversification)"""
        opportunities = []

        # Find pairs with very low correlation
        low_corr_pairs = [
            f"{c.symbol_pair[0]}-{c.symbol_pair[1]}"
            for c in correlations
            if abs(c.correlation_coefficient) < 0.2 and c.confidence_score > 0.5
        ]

        if low_corr_pairs:
            opportunities.append(
                f"Low correlation pairs: {', '.join(low_corr_pairs[:3])}"
            )

        return opportunities

    def _get_cached_summary(self) -> MarketCorrelationSummary:
        """Get cached market correlation summary"""
        # Simplified - would need proper caching in production
        return self._get_empty_summary()

    def _get_empty_summary(self) -> MarketCorrelationSummary:
        """Get empty correlation summary when insufficient data"""
        return MarketCorrelationSummary(
            total_pairs_analyzed=0,
            average_correlation=0.0,
            highly_correlated_pairs=[],
            market_sync_level=0.0,
            sector_correlations={},
            correlation_trend="stable",
            risk_concentration=0.0,
            diversification_opportunities=["Insufficient data for analysis"],
        )

    def _get_empty_correlation_signals(
        self, symbol1: str, symbol2: str
    ) -> CorrelationSignals:
        """Get empty correlation signals when analysis fails"""
        return CorrelationSignals(
            symbol_pair=(symbol1, symbol2),
            correlation_coefficient=0.0,
            correlation_strength="none",
            vpin_correlation=0.0,
            intensity_correlation=0.0,
            flow_correlation=0.0,
            timing_correlation=0.0,
            lead_lag_relationship="no_clear_lead",
            lead_lag_strength=0.0,
            arbitrage_opportunity=False,
            divergence_score=0.0,
            market_wide_sync=0.0,
            confidence_score=0.0,
            trading_implications=["Insufficient data for correlation analysis"],
        )
