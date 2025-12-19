"""
Multi-Exchange Correlation Analyzer
====================================

Cross-exchange order flow correlation analysis for institutional signal validation.
Detects simultaneous institutional activity across multiple exchanges.

True institutional dumping appears correlated across major exchanges simultaneously.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional, NamedTuple
from dataclasses import dataclass
import logging
from collections import deque
import asyncio
from scipy.stats import pearsonr
import ccxt

logger = logging.getLogger(__name__)


@dataclass
class ExchangeSignal:
    """Signal data from individual exchange"""

    exchange_name: str
    symbol: str
    signal_value: float
    signal_zscore: float
    timestamp: pd.Timestamp
    volume: float
    price_change: float


@dataclass
class CorrelationSignal:
    """Cross-exchange correlation signal"""

    correlation_coefficient: float
    correlation_zscore: float
    exchange_signals: List[ExchangeSignal]
    avg_signal_strength: float
    consensus_direction: str  # 'BUY', 'SELL', 'MIXED'
    timestamp: pd.Timestamp
    is_institutional: bool


class MultiExchangeCorrelation:
    """
    Multi-Exchange Correlation Analyzer

    Analyzes order flow signals across multiple exchanges to identify
    coordinated institutional activity.
    """

    def __init__(
        self,
        exchanges: List[str] = ["binance", "bybit", "bitget"],
        symbols: List[str] = ["BTC/USDT", "ETH/USDT"],
        correlation_window: int = 100,
        correlation_threshold: float = 0.7,
        zscore_threshold: float = 1.5,
    ):
        """
        Initialize multi-exchange correlation analyzer

        Args:
            exchanges: List of exchange names to monitor
            symbols: List of symbols to track
            correlation_window: Window size for correlation calculation
            correlation_threshold: Minimum correlation for institutional signal
            zscore_threshold: Z-score threshold for significant correlation
        """
        self.exchanges = exchanges
        self.symbols = symbols
        self.correlation_window = correlation_window
        self.correlation_threshold = correlation_threshold
        self.zscore_threshold = zscore_threshold

        # Signal history for each exchange/symbol pair
        self.signal_history: Dict[str, deque] = {}

        # Initialize history storage
        for exchange in exchanges:
            for symbol in symbols:
                key = f"{exchange}:{symbol}"
                self.signal_history[key] = deque(maxlen=correlation_window)

        # Correlation history
        self.correlation_history: deque = deque(maxlen=correlation_window)

        # Exchange connections
        self.exchange_connections: Dict[str, ccxt.Exchange] = {}

    def add_exchange_signal(self, signal: ExchangeSignal):
        """
        Add signal from individual exchange to history

        Args:
            signal: Exchange signal to add
        """
        key = f"{signal.exchange_name}:{signal.symbol}"

        if key in self.signal_history:
            self.signal_history[key].append(
                {
                    "value": signal.signal_value,
                    "zscore": signal.signal_zscore,
                    "timestamp": signal.timestamp,
                    "volume": signal.volume,
                    "price_change": signal.price_change,
                }
            )

    def calculate_cross_exchange_correlation(
        self, symbol: str, current_timestamp: pd.Timestamp
    ) -> Optional[CorrelationSignal]:
        """
        Calculate correlation across exchanges for specific symbol

        Args:
            symbol: Symbol to analyze
            current_timestamp: Current timestamp

        Returns:
            Correlation signal or None if insufficient data
        """
        # Collect signal series from all exchanges
        exchange_series = {}

        for exchange in self.exchanges:
            key = f"{exchange}:{symbol}"
            if key in self.signal_history and len(self.signal_history[key]) >= 10:
                # Extract signal values
                series = [s["value"] for s in self.signal_history[key]]
                exchange_series[exchange] = series

        # Need at least 2 exchanges for correlation
        if len(exchange_series) < 2:
            return None

        # Calculate pairwise correlations
        correlations = []
        exchange_pairs = []

        exchange_names = list(exchange_series.keys())
        for i in range(len(exchange_names)):
            for j in range(i + 1, len(exchange_names)):
                ex1, ex2 = exchange_names[i], exchange_names[j]
                series1, series2 = exchange_series[ex1], exchange_series[ex2]

                # Align series (use minimum length)
                min_len = min(len(series1), len(series2))
                if min_len >= 10:
                    corr, p_value = pearsonr(series1[-min_len:], series2[-min_len:])
                    if not np.isnan(corr):
                        correlations.append(corr)
                        exchange_pairs.append((ex1, ex2))

        if not correlations:
            return None

        # Calculate average correlation
        avg_correlation = np.mean(correlations)

        # Calculate correlation z-score
        correlation_zscore = self._calculate_correlation_zscore(avg_correlation)

        # Get current signals from each exchange
        current_signals = []
        for exchange in exchange_names:
            key = f"{exchange}:{symbol}"
            if key in self.signal_history and self.signal_history[key]:
                latest = self.signal_history[key][-1]
                current_signals.append(
                    ExchangeSignal(
                        exchange_name=exchange,
                        symbol=symbol,
                        signal_value=latest["value"],
                        signal_zscore=latest["zscore"],
                        timestamp=latest["timestamp"],
                        volume=latest["volume"],
                        price_change=latest["price_change"],
                    )
                )

        # Calculate average signal strength
        avg_signal_strength = np.mean([abs(s.signal_zscore) for s in current_signals])

        # Determine consensus direction
        positive_signals = sum(1 for s in current_signals if s.signal_zscore > 0)
        negative_signals = sum(1 for s in current_signals if s.signal_zscore < 0)

        if positive_signals > negative_signals:
            consensus_direction = "BUY"
        elif negative_signals > positive_signals:
            consensus_direction = "SELL"
        else:
            consensus_direction = "MIXED"

        # Determine if institutional (high correlation + consensus)
        is_institutional = (
            avg_correlation > self.correlation_threshold
            and correlation_zscore > self.zscore_threshold
            and consensus_direction != "MIXED"
        )

        # Store correlation in history
        self.correlation_history.append(avg_correlation)

        return CorrelationSignal(
            correlation_coefficient=avg_correlation,
            correlation_zscore=correlation_zscore,
            exchange_signals=current_signals,
            avg_signal_strength=avg_signal_strength,
            consensus_direction=consensus_direction,
            timestamp=current_timestamp,
            is_institutional=is_institutional,
        )

    def _calculate_correlation_zscore(self, current_correlation: float) -> float:
        """
        Calculate z-score for current correlation value

        Args:
            current_correlation: Current correlation coefficient

        Returns:
            Z-score value
        """
        if len(self.correlation_history) < 3:
            return 0.0

        correlations = list(self.correlation_history)
        mean_corr = np.mean(correlations)
        std_corr = np.std(correlations)

        if std_corr == 0:
            return 0.0

        return (current_correlation - mean_corr) / std_corr

    def detect_arbitrage_opportunities(self, symbol: str) -> Dict:
        """
        Detect arbitrage opportunities across exchanges

        Args:
            symbol: Symbol to analyze

        Returns:
            Dictionary with arbitrage analysis
        """
        opportunities = []

        # Get latest signals from all exchanges
        latest_signals = {}
        for exchange in self.exchanges:
            key = f"{exchange}:{symbol}"
            if key in self.signal_history and self.signal_history[key]:
                latest = self.signal_history[key][-1]
                latest_signals[exchange] = latest

        # Need at least 2 exchanges
        if len(latest_signals) < 2:
            return {"opportunities": [], "max_spread": 0.0}

        # Calculate price differences
        exchange_names = list(latest_signals.keys())
        for i in range(len(exchange_names)):
            for j in range(len(exchange_names)):
                if i != j:
                    ex1, ex2 = exchange_names[i], exchange_names[j]
                    price_diff = (
                        latest_signals[ex1]["price_change"]
                        - latest_signals[ex2]["price_change"]
                    )

                    if abs(price_diff) > 0.001:  # 0.1% threshold
                        opportunities.append(
                            {
                                "exchange1": ex1,
                                "exchange2": ex2,
                                "price_difference": price_diff,
                                "signal_strength": abs(
                                    latest_signals[ex1]["zscore"]
                                    - latest_signals[ex2]["zscore"]
                                ),
                            }
                        )

        max_spread = max(
            [abs(opp["price_difference"]) for opp in opportunities], default=0.0
        )

        return {
            "opportunities": opportunities[:5],  # Top 5 opportunities
            "max_spread": max_spread,
            "opportunity_count": len(opportunities),
        }

    def get_institutional_confidence_score(
        self, correlation_signal: CorrelationSignal
    ) -> Dict:
        """
        Calculate confidence score for institutional activity

        Args:
            correlation_signal: Correlation signal to analyze

        Returns:
            Dictionary with confidence metrics
        """
        if not correlation_signal:
            return {"confidence_score": 0.0, "institutional_probability": 0.0}

        # Base confidence from correlation strength
        correlation_confidence = min(
            abs(correlation_signal.correlation_coefficient) * 1.5, 1.0
        )

        # Z-score confidence
        zscore_confidence = min(abs(correlation_signal.correlation_zscore) / 2.0, 1.0)

        # Signal strength confidence
        signal_confidence = min(correlation_signal.avg_signal_strength / 2.0, 1.0)

        # Exchange consensus confidence
        consensus_confidence = (
            1.0 if correlation_signal.consensus_direction != "MIXED" else 0.5
        )

        # Number of exchanges confidence
        exchange_confidence = min(len(correlation_signal.exchange_signals) / 3.0, 1.0)

        # Overall confidence score
        confidence_score = (
            correlation_confidence * 0.3
            + zscore_confidence * 0.2
            + signal_confidence * 0.2
            + consensus_confidence * 0.2
            + exchange_confidence * 0.1
        )

        # Institutional probability
        institutional_probability = (
            confidence_score
            if correlation_signal.is_institutional
            else confidence_score * 0.5
        )

        return {
            "confidence_score": confidence_score,
            "institutional_probability": institutional_probability,
            "correlation_confidence": correlation_confidence,
            "zscore_confidence": zscore_confidence,
            "signal_confidence": signal_confidence,
            "consensus_confidence": consensus_confidence,
            "exchange_confidence": exchange_confidence,
            "exchange_count": len(correlation_signal.exchange_signals),
        }

    def get_cross_exchange_flow_analysis(self, symbol: str) -> Dict:
        """
        Analyze cross-exchange order flow patterns

        Args:
            symbol: Symbol to analyze

        Returns:
            Dictionary with flow analysis
        """
        flow_data = {}

        for exchange in self.exchanges:
            key = f"{exchange}:{symbol}"
            if key in self.signal_history and len(self.signal_history[key]) >= 10:
                history = list(self.signal_history[key])

                # Calculate flow metrics
                recent_signals = [h["value"] for h in history[-20:]]  # Last 20 signals
                avg_flow = np.mean(recent_signals)
                flow_volatility = np.std(recent_signals)

                # Volume analysis
                recent_volumes = [h["volume"] for h in history[-20:]]
                avg_volume = np.mean(recent_volumes)
                volume_trend = np.polyfit(
                    range(len(recent_volumes)), recent_volumes, 1
                )[0]

                flow_data[exchange] = {
                    "avg_flow": avg_flow,
                    "flow_volatility": flow_volatility,
                    "avg_volume": avg_volume,
                    "volume_trend": volume_trend,
                    "signal_count": len(history),
                }

        if not flow_data:
            return {"analysis": "INSUFFICIENT_DATA"}

        # Identify leading exchange (highest volume/trend)
        leading_exchange = max(
            flow_data.keys(),
            key=lambda x: flow_data[x]["avg_volume"] * flow_data[x]["volume_trend"],
        )

        # Calculate flow divergence
        flows = [data["avg_flow"] for data in flow_data.values()]
        flow_divergence = np.std(flows)

        return {
            "flow_data": flow_data,
            "leading_exchange": leading_exchange,
            "flow_divergence": flow_divergence,
            "exchange_count": len(flow_data),
            "analysis": "COMPLETE",
        }

    def reset(self):
        """Reset correlation analyzer state"""
        for key in self.signal_history:
            self.signal_history[key].clear()
        self.correlation_history.clear()
        logger.info("Multi-Exchange Correlation analyzer reset")
