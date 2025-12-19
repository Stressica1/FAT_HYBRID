"""
Quote Imbalance Detector
=========================

Real-time quote imbalance analysis for detecting institutional order flow pressure.
Based on bid/ask size imbalances and quote dynamics.

Identifies aggressive institutional orders through quote size disparities.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional, NamedTuple
from dataclasses import dataclass
import logging
from collections import deque
import asyncio

logger = logging.getLogger(__name__)


@dataclass
class QuoteSnapshot:
    """Real-time quote snapshot"""

    best_bid_price: float
    best_bid_size: float
    best_ask_price: float
    best_ask_size: float
    timestamp: pd.Timestamp
    symbol: str


@dataclass
class QuoteImbalanceSignal:
    """Quote imbalance signal data"""

    imbalance_ratio: float
    imbalance_zscore: float
    size_ratio: float
    price_level: float
    bid_size: float
    ask_size: float
    spread: float
    spread_pct: float
    timestamp: pd.Timestamp
    signal_strength: str  # 'WEAK', 'MODERATE', 'STRONG', 'EXTREME'
    direction: str  # 'BUY_PRESSURE', 'SELL_PRESSURE', 'BALANCED'


class QuoteImbalanceDetector:
    """
    Quote Imbalance Detector

    Analyzes best bid/ask quote imbalances to detect institutional order flow.
    Large size imbalances often indicate institutional positioning.
    """

    def __init__(
        self,
        normalization_window: int = 300,  # 5 minutes at 1-second updates
        zscore_threshold: float = 1.5,
        extreme_threshold: float = 2.5,
        min_quote_size: float = 1000.0,
    ):  # Minimum size for meaningful signals
        """
        Initialize quote imbalance detector

        Args:
            normalization_window: Window size for rolling statistics
            zscore_threshold: Z-score threshold for significant imbalance
            extreme_threshold: Z-score threshold for extreme imbalance
            min_quote_size: Minimum quote size to consider
        """
        self.normalization_window = normalization_window
        self.zscore_threshold = zscore_threshold
        self.extreme_threshold = extreme_threshold
        self.min_quote_size = min_quote_size

        # Historical data for normalization
        self.imbalance_history = deque(maxlen=normalization_window)
        self.size_ratio_history = deque(maxlen=normalization_window)

        # Rolling statistics
        self.rolling_mean = 0.0
        self.rolling_std = 1.0

        # Previous quote state
        self.prev_quote: Optional[QuoteSnapshot] = None

    def calculate_quote_imbalance(
        self, current_quote: QuoteSnapshot
    ) -> Optional[QuoteImbalanceSignal]:
        """
        Calculate quote imbalance from current quote snapshot

        Args:
            current_quote: Current quote data

        Returns:
            Quote imbalance signal or None if insufficient data
        """
        # Filter out small quotes
        if (
            current_quote.best_bid_size < self.min_quote_size
            and current_quote.best_ask_size < self.min_quote_size
        ):
            return None

        # Calculate raw imbalance ratio
        total_size = current_quote.best_bid_size + current_quote.best_ask_size
        if total_size == 0:
            return None

        imbalance_ratio = (
            current_quote.best_bid_size - current_quote.best_ask_size
        ) / total_size

        # Calculate size ratio (bid/ask)
        size_ratio = current_quote.best_bid_size / max(current_quote.best_ask_size, 1)

        # Calculate spread metrics
        spread = current_quote.best_ask_price - current_quote.best_bid_price
        mid_price = (current_quote.best_bid_price + current_quote.best_ask_price) / 2
        spread_pct = (spread / mid_price) * 100 if mid_price > 0 else 0

        # Update history
        self.imbalance_history.append(imbalance_ratio)
        self.size_ratio_history.append(size_ratio)

        # Update rolling statistics
        self._update_rolling_stats()

        # Calculate z-score
        if self.rolling_std > 0:
            imbalance_zscore = (imbalance_ratio - self.rolling_mean) / self.rolling_std
        else:
            imbalance_zscore = 0.0

        # Determine signal strength
        abs_zscore = abs(imbalance_zscore)
        if abs_zscore > self.extreme_threshold:
            signal_strength = "EXTREME"
        elif abs_zscore > self.zscore_threshold * 1.5:
            signal_strength = "STRONG"
        elif abs_zscore > self.zscore_threshold:
            signal_strength = "MODERATE"
        elif abs_zscore > self.zscore_threshold * 0.5:
            signal_strength = "WEAK"
        else:
            signal_strength = "NEUTRAL"

        # Determine direction
        if imbalance_zscore > self.zscore_threshold:
            direction = "BUY_PRESSURE"
        elif imbalance_zscore < -self.zscore_threshold:
            direction = "SELL_PRESSURE"
        else:
            direction = "BALANCED"

        # Store previous quote
        self.prev_quote = current_quote

        return QuoteImbalanceSignal(
            imbalance_ratio=imbalance_ratio,
            imbalance_zscore=imbalance_zscore,
            size_ratio=size_ratio,
            price_level=mid_price,
            bid_size=current_quote.best_bid_size,
            ask_size=current_quote.best_ask_size,
            spread=spread,
            spread_pct=spread_pct,
            timestamp=current_quote.timestamp,
            signal_strength=signal_strength,
            direction=direction,
        )

    def _update_rolling_stats(self):
        """Update rolling mean and standard deviation"""
        if len(self.imbalance_history) >= 10:
            self.rolling_mean = np.mean(list(self.imbalance_history))
            self.rolling_std = np.std(list(self.imbalance_history))

            # Prevent division by zero
            if self.rolling_std == 0:
                self.rolling_std = 1.0

    def detect_spoofing_patterns(self, current_quote: QuoteSnapshot) -> Dict:
        """
        Detect potential spoofing patterns in quote data

        Args:
            current_quote: Current quote snapshot

        Returns:
            Dictionary with spoofing indicators
        """
        if self.prev_quote is None:
            return {"spoofing_probability": 0.0, "indicators": []}

        indicators = []
        spoofing_score = 0.0

        # Check for sudden large quote size changes
        bid_size_change = abs(
            current_quote.best_bid_size - self.prev_quote.best_bid_size
        )
        ask_size_change = abs(
            current_quote.best_ask_size - self.prev_quote.best_ask_size
        )

        # Large size changes could indicate spoofing
        if bid_size_change > self.prev_quote.best_bid_size * 2:
            indicators.append("LARGE_BID_SIZE_CHANGE")
            spoofing_score += 0.3

        if ask_size_change > self.prev_quote.best_ask_size * 2:
            indicators.append("LARGE_ASK_SIZE_CHANGE")
            spoofing_score += 0.3

        # Check for spread manipulation
        current_spread = current_quote.best_ask_price - current_quote.best_bid_price
        prev_spread = self.prev_quote.best_ask_price - self.prev_quote.best_bid_price

        if current_spread > prev_spread * 2:
            indicators.append("SPREAD_WIDENING")
            spoofing_score += 0.2

        # Check for imbalance reversal (potential spoof layering)
        current_imbalance = (
            current_quote.best_bid_size - current_quote.best_ask_size
        ) / (current_quote.best_bid_size + current_quote.best_ask_size)
        prev_imbalance = (
            self.prev_quote.best_bid_size - self.prev_quote.best_ask_size
        ) / (self.prev_quote.best_bid_size + self.prev_quote.best_ask_size)

        if current_imbalance * prev_imbalance < 0:  # Sign reversal
            indicators.append("IMBALANCE_REVERSAL")
            spoofing_score += 0.2

        return {
            "spoofing_probability": min(spoofing_score, 1.0),
            "indicators": indicators,
            "bid_size_change": bid_size_change,
            "ask_size_change": ask_size_change,
            "spread_change": current_spread - prev_spread,
        }

    def calculate_liquidity_score(self, signal: QuoteImbalanceSignal) -> Dict:
        """
        Calculate liquidity quality score based on quote characteristics

        Args:
            signal: Quote imbalance signal

        Returns:
            Dictionary with liquidity metrics
        """
        if not signal:
            return {"liquidity_score": 0.0, "quality": "POOR"}

        # Base liquidity score from total size
        total_size = signal.bid_size + signal.ask_size
        size_score = min(total_size / 1000000, 1.0)  # Normalize to $1M

        # Spread quality (tighter spread = better liquidity)
        spread_score = max(0, 1 - (signal.spread_pct / 1.0))  # Normalize to 1% spread

        # Balance score (balanced quotes indicate stable liquidity)
        balance_score = 1 - abs(signal.imbalance_ratio)

        # Overall liquidity score
        liquidity_score = size_score * 0.5 + spread_score * 0.3 + balance_score * 0.2

        # Determine quality
        if liquidity_score > 0.8:
            quality = "EXCELLENT"
        elif liquidity_score > 0.6:
            quality = "GOOD"
        elif liquidity_score > 0.4:
            quality = "FAIR"
        else:
            quality = "POOR"

        return {
            "liquidity_score": liquidity_score,
            "quality": quality,
            "size_score": size_score,
            "spread_score": spread_score,
            "balance_score": balance_score,
            "total_size": total_size,
            "spread_pct": signal.spread_pct,
        }

    def get_institutional_quote_pressure(self, signal: QuoteImbalanceSignal) -> Dict:
        """
        Assess institutional pressure from quote imbalance

        Args:
            signal: Quote imbalance signal

        Returns:
            Dictionary with pressure assessment
        """
        if not signal:
            return {"pressure_score": 0.0, "confidence": 0.0}

        # Base pressure from z-score magnitude
        pressure_score = abs(signal.imbalance_zscore)

        # Confidence based on quote size and signal strength
        size_confidence = min(
            (signal.bid_size + signal.ask_size) / 500000, 1.0
        )  # Normalize to $500K

        strength_confidence = {
            "EXTREME": 1.0,
            "STRONG": 0.8,
            "MODERATE": 0.6,
            "WEAK": 0.4,
            "NEUTRAL": 0.2,
        }.get(signal.signal_strength, 0.2)

        # Overall confidence
        confidence = (size_confidence + strength_confidence) / 2

        # Adjusted pressure score
        adjusted_pressure = pressure_score * confidence

        # Institutional likelihood (higher for extreme signals)
        institutional_likelihood = min(adjusted_pressure / 2.0, 1.0)

        return {
            "pressure_score": adjusted_pressure,
            "raw_zscore": signal.imbalance_zscore,
            "confidence": confidence,
            "direction": signal.direction,
            "signal_strength": signal.signal_strength,
            "institutional_likelihood": institutional_likelihood,
            "size_confidence": size_confidence,
            "strength_confidence": strength_confidence,
        }

    def get_market_microstructure_state(self, signal: QuoteImbalanceSignal) -> Dict:
        """
        Determine current market microstructure state

        Args:
            signal: Quote imbalance signal

        Returns:
            Dictionary with market state assessment
        """
        if not signal:
            return {"state": "UNKNOWN", "regime": "NEUTRAL"}

        # Determine market regime based on imbalance and spread
        imbalance_abs = abs(signal.imbalance_ratio)

        if signal.spread_pct > 0.5:  # Wide spread
            if imbalance_abs > 0.7:
                state = "VOLATILE_IMBALANCED"
                regime = "HIGH_VOLATILITY"
            else:
                state = "VOLATILE_BALANCED"
                regime = "MODERATE_VOLATILITY"
        else:  # Tight spread
            if imbalance_abs > 0.7:
                state = "STABLE_IMBALANCED"
                regime = "DIRECTIONAL_PRESSURE"
            else:
                state = "STABLE_BALANCED"
                regime = "NEUTRAL"

        # Add institutional activity indicator
        institutional_activity = (
            abs(signal.imbalance_zscore) > self.zscore_threshold
            and (signal.bid_size + signal.ask_size) > 100000
        )

        return {
            "state": state,
            "regime": regime,
            "spread_regime": "WIDE" if signal.spread_pct > 0.2 else "TIGHT",
            "imbalance_regime": "HIGH" if imbalance_abs > 0.5 else "LOW",
            "institutional_activity": institutional_activity,
            "liquidity_condition": (
                "HIGH"
                if signal.spread_pct < 0.1
                else "NORMAL" if signal.spread_pct < 0.3 else "LOW"
            ),
        }

    def reset(self):
        """Reset detector state"""
        self.imbalance_history.clear()
        self.size_ratio_history.clear()
        self.prev_quote = None
        self.rolling_mean = 0.0
        self.rolling_std = 1.0
        logger.info("Quote Imbalance detector reset")
