"""
Institutional Signal Aggregator
================================

Hierarchical signal aggregation system combining VPIN toxicity detection,
Order Flow Imbalance, Quote Imbalance, and Multi-Exchange Correlation.

Uses VPIN-CDF as primary toxicity filter with multi-signal confirmation for
maximum institutional dumping detection accuracy.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional, NamedTuple
from dataclasses import dataclass
import logging
from collections import deque
from datetime import datetime, timedelta
import asyncio

from .vpin_detector import VPINSignal, VPINToxicityDetector
from .order_flow_imbalance import OFISignal, OrderFlowImbalanceDetector
from .quote_imbalance import QuoteImbalanceSignal, QuoteImbalanceDetector
from .multi_exchange_correlation import CorrelationSignal, MultiExchangeCorrelation

logger = logging.getLogger(__name__)


@dataclass
class InstitutionalSignal:
    """Final institutional dumping signal"""

    signal_type: str  # 'INSTITUTIONAL_DUMPING', 'INSTITUTIONAL_ACCUMULATION', 'NEUTRAL'
    confidence: float  # 0.0 to 1.0
    strength: str  # 'WEAK', 'MODERATE', 'STRONG', 'EXTREME'
    direction: str  # 'SELL', 'BUY', 'NEUTRAL'
    primary_trigger: str  # Which signal triggered this
    confirming_signals: List[str]  # Which signals confirmed
    vpin_data: Optional[VPINSignal]
    ofi_data: Optional[OFISignal]
    quote_data: Optional[QuoteImbalanceSignal]
    correlation_data: Optional[CorrelationSignal]
    timestamp: pd.Timestamp
    is_actionable: bool  # Whether signal meets all criteria for trading
    decay_factor: float  # Signal strength decay over time


@dataclass
class SignalWeights:
    """Signal weighting configuration"""

    vpin_weight: float = 0.4  # Primary toxicity filter
    ofi_weight: float = 0.25  # Order flow pressure
    quote_weight: float = 0.2  # Quote imbalance
    correlation_weight: float = 0.15  # Cross-exchange validation


class InstitutionalSignalAggregator:
    """
    Hierarchical Institutional Signal Aggregator

    Implements a multi-layered signal detection system:
    1. VPIN-CDF acts as primary toxicity filter
    2. Requires 2+ confirmations from other signals
    3. Handles conflicting signals with correlation-based tie-breaking
    4. Implements signal decay for time-sensitive trading
    """

    def __init__(
        self,
        vpin_detector: VPINToxicityDetector,
        ofi_detector: OrderFlowImbalanceDetector,
        quote_detector: QuoteImbalanceDetector,
        correlation_analyzer: MultiExchangeCorrelation,
        weights: Optional[SignalWeights] = None,
        vpin_toxicity_threshold: float = 0.5,
        confirmation_threshold: int = 2,
        correlation_threshold: float = 0.7,
        signal_half_life: int = 30,
    ):  # seconds
        """
        Initialize signal aggregator

        Args:
            vpin_detector: VPIN toxicity detector instance
            ofi_detector: Order flow imbalance detector instance
            quote_detector: Quote imbalance detector instance
            correlation_analyzer: Multi-exchange correlation analyzer
            weights: Signal weighting configuration
            vpin_toxicity_threshold: Minimum VPIN z-score for toxicity
            confirmation_threshold: Minimum confirming signals required
            correlation_threshold: Minimum correlation for cross-exchange validation
            signal_half_life: Half-life for signal decay (seconds)
        """
        self.vpin_detector = vpin_detector
        self.ofi_detector = ofi_detector
        self.quote_detector = quote_detector
        self.correlation_analyzer = correlation_analyzer

        self.weights = weights or SignalWeights()
        self.vpin_toxicity_threshold = vpin_toxicity_threshold
        self.confirmation_threshold = confirmation_threshold
        self.correlation_threshold = correlation_threshold
        self.signal_half_life = signal_half_life

        # Signal history for decay calculation
        self.signal_history: deque = deque(maxlen=100)

        # Performance tracking
        self.signal_stats = {
            "total_signals": 0,
            "dumping_signals": 0,
            "accumulation_signals": 0,
            "actionable_signals": 0,
            "false_positives": 0,
        }

    def aggregate_signals(
        self,
        vpin_signal: Optional[VPINSignal],
        ofi_signal: Optional[OFISignal],
        quote_signal: Optional[QuoteImbalanceSignal],
        correlation_signal: Optional[CorrelationSignal],
    ) -> Optional[InstitutionalSignal]:
        """
        Aggregate all signals into final institutional signal

        Args:
            vpin_signal: VPIN toxicity signal
            ofi_signal: Order flow imbalance signal
            quote_signal: Quote imbalance signal
            correlation_signal: Multi-exchange correlation signal

        Returns:
            Final institutional signal or None if no significant signal
        """
        current_time = pd.Timestamp.now()

        # Step 1: VPIN Primary Toxicity Filter
        if not vpin_signal or vpin_signal.vpin_zscore <= self.vpin_toxicity_threshold:
            return None

        # Step 2: Collect confirming signals
        confirming_signals = []
        signal_scores = {}

        # Check OFI confirmation
        if ofi_signal and abs(ofi_signal.ofi_zscore) > 1.5:
            confirming_signals.append("OFI")
            signal_scores["OFI"] = abs(ofi_signal.ofi_zscore)

        # Check Quote Imbalance confirmation
        if quote_signal and abs(quote_signal.imbalance_zscore) > 1.5:
            confirming_signals.append("QUOTE")
            signal_scores["QUOTE"] = abs(quote_signal.imbalance_zscore)

        # Check Correlation confirmation
        if (
            correlation_signal
            and correlation_signal.correlation_coefficient > self.correlation_threshold
        ):
            confirming_signals.append("CORRELATION")
            signal_scores["CORRELATION"] = correlation_signal.correlation_coefficient

        # Step 3: Require minimum confirmations
        if len(confirming_signals) < self.confirmation_threshold:
            return None

        # Step 4: Determine signal direction and strength
        direction_votes = {"SELL": 0, "BUY": 0, "NEUTRAL": 0}
        strength_scores = []

        # VPIN direction (toxicity usually indicates selling)
        if vpin_signal.is_toxic:
            direction_votes["SELL"] += (
                self.weights.vpin_weight * 2
            )  # Double weight for toxicity
            strength_scores.append(abs(vpin_signal.vpin_zscore))

        # OFI direction
        if ofi_signal:
            if ofi_signal.direction == "SELLING_PRESSURE":
                direction_votes["SELL"] += self.weights.ofi_weight
            elif ofi_signal.direction == "BUYING_PRESSURE":
                direction_votes["BUY"] += self.weights.ofi_weight
            strength_scores.append(abs(ofi_signal.ofi_zscore))

        # Quote direction
        if quote_signal:
            if quote_signal.direction == "SELL_PRESSURE":
                direction_votes["SELL"] += self.weights.quote_weight
            elif quote_signal.direction == "BUY_PRESSURE":
                direction_votes["BUY"] += self.weights.quote_weight
            strength_scores.append(abs(quote_signal.imbalance_zscore))

        # Correlation direction
        if correlation_signal:
            if correlation_signal.consensus_direction == "SELL":
                direction_votes["SELL"] += self.weights.correlation_weight
            elif correlation_signal.consensus_direction == "BUY":
                direction_votes["BUY"] += self.weights.correlation_weight
            strength_scores.append(correlation_signal.avg_signal_strength)

        # Determine final direction
        final_direction = max(direction_votes, key=direction_votes.get)

        # Handle conflicts (tie-breaking)
        if direction_votes["SELL"] == direction_votes["BUY"]:
            # Use correlation as tie-breaker if available
            if correlation_signal and correlation_signal.correlation_coefficient > 0.8:
                final_direction = correlation_signal.consensus_direction
            else:
                # Use highest signal strength as tie-breaker
                final_direction = "NEUTRAL"  # Conservative approach

        # Step 5: Calculate overall confidence and strength
        avg_strength = np.mean(strength_scores) if strength_scores else 0.0

        # Confidence based on signal agreement and correlation
        signal_agreement = len(confirming_signals) / 3.0  # Max 3 confirming signals
        correlation_confidence = (
            correlation_signal.correlation_coefficient if correlation_signal else 0.0
        )

        confidence = signal_agreement * 0.6 + correlation_confidence * 0.4

        # Determine signal strength category
        if avg_strength > 3.0:
            strength = "EXTREME"
        elif avg_strength > 2.0:
            strength = "STRONG"
        elif avg_strength > 1.5:
            strength = "MODERATE"
        else:
            strength = "WEAK"

        # Step 6: Determine signal type and actionability
        if final_direction == "SELL" and confidence > 0.7:
            signal_type = "INSTITUTIONAL_DUMPING"
            is_actionable = True
        elif final_direction == "BUY" and confidence > 0.7:
            signal_type = "INSTITUTIONAL_ACCUMULATION"
            is_actionable = True
        else:
            signal_type = "NEUTRAL"
            is_actionable = False

        # Step 7: Calculate decay factor
        decay_factor = self._calculate_decay_factor(current_time)

        # Create final signal
        institutional_signal = InstitutionalSignal(
            signal_type=signal_type,
            confidence=confidence,
            strength=strength,
            direction=final_direction,
            primary_trigger="VPIN",
            confirming_signals=confirming_signals,
            vpin_data=vpin_signal,
            ofi_data=ofi_signal,
            quote_data=quote_signal,
            correlation_data=correlation_signal,
            timestamp=current_time,
            is_actionable=is_actionable,
            decay_factor=decay_factor,
        )

        # Step 8: Store and update statistics
        self.signal_history.append(institutional_signal)
        self._update_statistics(institutional_signal)

        return institutional_signal

    def _calculate_decay_factor(self, current_time: pd.Timestamp) -> float:
        """
        Calculate signal decay factor based on age

        Args:
            current_time: Current timestamp

        Returns:
            Decay factor (0.0 to 1.0)
        """
        if not self.signal_history:
            return 1.0

        # Find most recent signal
        latest_signal = self.signal_history[-1]
        age_seconds = (current_time - latest_signal.timestamp).total_seconds()

        # Exponential decay
        decay = np.exp(-age_seconds / self.signal_half_life)
        return max(0.1, min(1.0, decay))

    def _update_statistics(self, signal: InstitutionalSignal):
        """Update signal generation statistics"""
        self.signal_stats["total_signals"] += 1

        if signal.signal_type == "INSTITUTIONAL_DUMPING":
            self.signal_stats["dumping_signals"] += 1
        elif signal.signal_type == "INSTITUTIONAL_ACCUMULATION":
            self.signal_stats["accumulation_signals"] += 1

        if signal.is_actionable:
            self.signal_stats["actionable_signals"] += 1

    def handle_conflicting_signals(self, exchange_signals: Dict[str, Dict]) -> Dict:
        """
        Handle conflicting signals between exchanges

        Args:
            exchange_signals: Signals from different exchanges

        Returns:
            Resolution strategy and final decision
        """
        if not exchange_signals:
            return {"resolution": "INSUFFICIENT_DATA", "decision": "NEUTRAL"}

        # Calculate weighted scores by exchange volume
        weighted_scores = {}
        total_volume = 0

        for exchange, signal_data in exchange_signals.items():
            volume = signal_data.get("volume", 1.0)
            score = signal_data.get("signal_score", 0.0)

            weighted_scores[exchange] = score * volume
            total_volume += volume

        # Normalize by total volume
        for exchange in weighted_scores:
            weighted_scores[exchange] /= total_volume

        # Check correlation between exchanges
        correlations = []
        exchanges = list(exchange_signals.keys())

        for i in range(len(exchanges)):
            for j in range(i + 1, len(exchanges)):
                ex1, ex2 = exchanges[i], exchanges[j]
                # Simplified correlation check (would use real correlation in practice)
                signal_diff = abs(
                    exchange_signals[ex1].get("signal_score", 0)
                    - exchange_signals[ex2].get("signal_score", 0)
                )
                correlation = max(0, 1 - signal_diff / 2.0)
                correlations.append(correlation)

        avg_correlation = np.mean(correlations) if correlations else 0.0

        # Decision logic
        if avg_correlation < self.correlation_threshold:
            return {
                "resolution": "LOW_CORRELATION_DISCARD",
                "decision": "NEUTRAL",
                "correlation": avg_correlation,
                "reason": "Exchange signals uncorrelated - potential localized manipulation",
            }

        # Use highest weighted score as decision
        best_exchange = max(weighted_scores, key=weighted_scores.get)
        best_score = weighted_scores[best_exchange]

        if best_score > 1.5:
            decision = (
                "SELL"
                if exchange_signals[best_exchange].get("direction") == "SELL"
                else "BUY"
            )
        else:
            decision = "NEUTRAL"

        return {
            "resolution": "WEIGHTED_CONSENSUS",
            "decision": decision,
            "best_exchange": best_exchange,
            "correlation": avg_correlation,
            "weighted_scores": weighted_scores,
        }

    def get_signal_quality_metrics(self, signal: InstitutionalSignal) -> Dict:
        """
        Get detailed quality metrics for generated signal

        Args:
            signal: Institutional signal to analyze

        Returns:
            Dictionary with quality metrics
        """
        if not signal:
            return {"quality_score": 0.0, "reliability": "LOW"}

        # Component quality scores
        vpin_quality = (
            min(signal.vpin_data.vpin_zscore / 2.0, 1.0) if signal.vpin_data else 0.0
        )
        ofi_quality = (
            min(abs(signal.ofi_data.ofi_zscore) / 2.0, 1.0) if signal.ofi_data else 0.0
        )
        quote_quality = (
            min(abs(signal.quote_data.imbalance_zscore) / 2.0, 1.0)
            if signal.quote_data
            else 0.0
        )
        correlation_quality = (
            signal.correlation_data.correlation_coefficient
            if signal.correlation_data
            else 0.0
        )

        # Weighted quality score
        quality_score = (
            vpin_quality * self.weights.vpin_weight
            + ofi_quality * self.weights.ofi_weight
            + quote_quality * self.weights.quote_weight
            + correlation_quality * self.weights.correlation_weight
        )

        # Determine reliability
        if quality_score > 0.8 and signal.confidence > 0.8:
            reliability = "VERY_HIGH"
        elif quality_score > 0.6 and signal.confidence > 0.6:
            reliability = "HIGH"
        elif quality_score > 0.4 and signal.confidence > 0.4:
            reliability = "MEDIUM"
        else:
            reliability = "LOW"

        return {
            "quality_score": quality_score,
            "reliability": reliability,
            "vpin_quality": vpin_quality,
            "ofi_quality": ofi_quality,
            "quote_quality": quote_quality,
            "correlation_quality": correlation_quality,
            "confirmation_count": len(signal.confirming_signals),
            "signal_strength": signal.strength,
        }

    def get_performance_summary(self) -> Dict:
        """Get signal generation performance summary"""
        total = self.signal_stats["total_signals"]
        if total == 0:
            return {"performance": "NO_DATA"}

        actionable_rate = self.signal_stats["actionable_signals"] / total
        dumping_rate = self.signal_stats["dumping_signals"] / total
        accumulation_rate = self.signal_stats["accumulation_signals"] / total

        return {
            "total_signals": total,
            "actionable_rate": actionable_rate,
            "dumping_signal_rate": dumping_rate,
            "accumulation_signal_rate": accumulation_rate,
            "false_positive_rate": self.signal_stats["false_positives"] / total,
            "signal_quality": (
                "HIGH"
                if actionable_rate > 0.7
                else "MEDIUM" if actionable_rate > 0.4 else "LOW"
            ),
        }

    def reset(self):
        """Reset aggregator state"""
        self.signal_history.clear()
        self.signal_stats = {
            "total_signals": 0,
            "dumping_signals": 0,
            "accumulation_signals": 0,
            "actionable_signals": 0,
            "false_positives": 0,
        }
        logger.info("Institutional Signal Aggregator reset")
