"""
Order Flow Imbalance Detector
==============================

Multi-level order book imbalance analysis for detecting institutional pressure.
Based on research showing 0.154 correlation with future price movements.

Tracks changes in bid/ask volumes and prices across multiple depth levels.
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
class OrderBookLevel:
    """Single order book level data"""

    price: float
    size: float


@dataclass
class OrderBookSnapshot:
    """Complete order book snapshot"""

    bids: List[OrderBookLevel]
    asks: List[OrderBookLevel]
    timestamp: pd.Timestamp
    symbol: str


@dataclass
class OFISignal:
    """Order Flow Imbalance signal data"""

    ofi_value: float
    ofi_normalized: float
    ofi_zscore: float
    imbalance_ratio: float
    depth_level: int
    bid_volume: float
    ask_volume: float
    timestamp: pd.Timestamp
    direction: str  # 'BUYING_PRESSURE', 'SELLING_PRESSURE', 'NEUTRAL'


class OrderFlowImbalanceDetector:
    """
    Order Flow Imbalance (OFI) Detector

    Calculates order book imbalance across multiple depth levels to detect
    institutional buying/selling pressure before price movements.
    """

    def __init__(
        self,
        depth_levels: int = 10,
        normalization_window: int = 300,  # 5 minutes at 1-second updates
        zscore_threshold: float = 1.5,
        update_frequency: str = "1S",
    ):
        """
        Initialize OFI detector

        Args:
            depth_levels: Number of order book levels to analyze
            normalization_window: Window size for rolling statistics
            zscore_threshold: Z-score threshold for significant imbalance
            update_frequency: Update frequency for calculations
        """
        self.depth_levels = depth_levels
        self.normalization_window = normalization_window
        self.zscore_threshold = zscore_threshold
        self.update_frequency = update_frequency

        # Historical data for normalization
        self.ofi_history = deque(maxlen=normalization_window)
        self.imbalance_history = deque(maxlen=normalization_window)

        # Previous order book state
        self.prev_snapshot: Optional[OrderBookSnapshot] = None

        # Rolling statistics
        self.rolling_mean = 0.0
        self.rolling_std = 1.0

    def calculate_ofi(self, current_snapshot: OrderBookSnapshot) -> List[OFISignal]:
        """
        Calculate Order Flow Imbalance from order book changes

        Args:
            current_snapshot: Current order book snapshot

        Returns:
            List of OFI signals for different depth levels
        """
        if self.prev_snapshot is None:
            self.prev_snapshot = current_snapshot
            return []

        signals = []

        # Calculate OFI for each depth level
        for level in range(
            min(
                self.depth_levels,
                len(current_snapshot.bids),
                len(current_snapshot.asks),
            )
        ):

            ofi_signal = self._calculate_level_ofi(
                current_snapshot, self.prev_snapshot, level
            )

            if ofi_signal:
                signals.append(ofi_signal)

        # Update previous snapshot
        self.prev_snapshot = current_snapshot

        return signals

    def _calculate_level_ofi(
        self, current: OrderBookSnapshot, previous: OrderBookSnapshot, level: int
    ) -> Optional[OFISignal]:
        """
        Calculate OFI for specific depth level

        OFI formula based on Cont, Kukanov, and Stoikov (2014):
        OFI = Δbid_size * I(Δbid_price ≥ 0) - Δbid_size * I(Δbid_price ≤ 0)
              - Δask_size * I(Δask_price ≤ 0) + Δask_size * I(Δask_price ≥ 0)
        """
        if level >= len(current.bids) or level >= len(current.asks):
            return None

        if level >= len(previous.bids) or level >= len(previous.asks):
            return None

        # Current and previous bid/ask data
        curr_bid = current.bids[level]
        prev_bid = previous.bids[level]
        curr_ask = current.asks[level]
        prev_ask = previous.asks[level]

        # Calculate price and size changes
        bid_price_change = curr_bid.price - prev_bid.price
        bid_size_change = curr_bid.size - prev_bid.size
        ask_price_change = curr_ask.price - prev_ask.price
        ask_size_change = curr_ask.size - prev_ask.size

        # OFI calculation using indicator functions
        ofi = (
            bid_size_change * (1 if bid_price_change >= 0 else 0)
            - bid_size_change * (1 if bid_price_change <= 0 else 0)
            - ask_size_change * (1 if ask_price_change <= 0 else 0)
            + ask_size_change * (1 if ask_price_change >= 0 else 0)
        )

        # Calculate imbalance ratio
        total_volume = curr_bid.size + curr_ask.size
        if total_volume > 0:
            imbalance_ratio = (curr_bid.size - curr_ask.size) / total_volume
        else:
            imbalance_ratio = 0.0

        # Update history and calculate normalized values
        self.ofi_history.append(ofi)
        self.imbalance_history.append(imbalance_ratio)

        # Calculate rolling statistics
        self._update_rolling_stats()

        # Normalize OFI
        if self.rolling_std > 0:
            ofi_normalized = (ofi - self.rolling_mean) / self.rolling_std
        else:
            ofi_normalized = 0.0

        # Calculate z-score
        ofi_zscore = ofi_normalized

        # Determine direction
        if ofi_zscore > self.zscore_threshold:
            direction = "BUYING_PRESSURE"
        elif ofi_zscore < -self.zscore_threshold:
            direction = "SELLING_PRESSURE"
        else:
            direction = "NEUTRAL"

        return OFISignal(
            ofi_value=ofi,
            ofi_normalized=ofi_normalized,
            ofi_zscore=ofi_zscore,
            imbalance_ratio=imbalance_ratio,
            depth_level=level,
            bid_volume=curr_bid.size,
            ask_volume=curr_ask.size,
            timestamp=current.timestamp,
            direction=direction,
        )

    def _update_rolling_stats(self):
        """Update rolling mean and standard deviation"""
        if len(self.ofi_history) >= 10:
            self.rolling_mean = np.mean(list(self.ofi_history))
            self.rolling_std = np.std(list(self.ofi_history))

            # Prevent division by zero
            if self.rolling_std == 0:
                self.rolling_std = 1.0

    def get_aggregated_signal(self, signals: List[OFISignal]) -> Optional[OFISignal]:
        """
        Aggregate OFI signals across all depth levels

        Args:
            signals: List of OFI signals from different levels

        Returns:
            Aggregated OFI signal
        """
        if not signals:
            return None

        # Weight by depth level (deeper levels get higher weight)
        weights = [1.0 + (signal.depth_level * 0.1) for signal in signals]
        total_weight = sum(weights)

        # Calculate weighted average
        weighted_ofi = (
            sum(signal.ofi_value * weight for signal, weight in zip(signals, weights))
            / total_weight
        )
        weighted_imbalance = (
            sum(
                signal.imbalance_ratio * weight
                for signal, weight in zip(signals, weights)
            )
            / total_weight
        )
        weighted_zscore = (
            sum(signal.ofi_zscore * weight for signal, weight in zip(signals, weights))
            / total_weight
        )

        # Determine overall direction
        if weighted_zscore > self.zscore_threshold:
            direction = "BUYING_PRESSURE"
        elif weighted_zscore < -self.zscore_threshold:
            direction = "SELLING_PRESSURE"
        else:
            direction = "NEUTRAL"

        # Use the most recent timestamp
        latest_timestamp = max(signal.timestamp for signal in signals)

        return OFISignal(
            ofi_value=weighted_ofi,
            ofi_normalized=weighted_zscore,
            ofi_zscore=weighted_zscore,
            imbalance_ratio=weighted_imbalance,
            depth_level=-1,  # Indicates aggregated signal
            bid_volume=sum(signal.bid_volume for signal in signals),
            ask_volume=sum(signal.ask_volume for signal in signals),
            timestamp=latest_timestamp,
            direction=direction,
        )

    def calculate_imbalance_metrics(self, snapshot: OrderBookSnapshot) -> Dict:
        """
        Calculate additional imbalance metrics

        Args:
            snapshot: Current order book snapshot

        Returns:
            Dictionary with imbalance metrics
        """
        if not snapshot.bids or not snapshot.asks:
            return {}

        # Calculate volume at different depth levels
        bid_volumes = []
        ask_volumes = []

        for i in range(min(self.depth_levels, len(snapshot.bids), len(snapshot.asks))):
            bid_volumes.append(snapshot.bids[i].size)
            ask_volumes.append(snapshot.asks[i].size)

        # Calculate spread metrics
        best_bid = snapshot.bids[0].price
        best_ask = snapshot.asks[0].price
        spread = best_ask - best_bid
        mid_price = (best_bid + best_ask) / 2
        spread_pct = (spread / mid_price) * 100

        # Calculate depth imbalance
        total_bid_volume = sum(bid_volumes)
        total_ask_volume = sum(ask_volumes)

        if total_bid_volume + total_ask_volume > 0:
            depth_imbalance = (total_bid_volume - total_ask_volume) / (
                total_bid_volume + total_ask_volume
            )
        else:
            depth_imbalance = 0.0

        # Calculate slope of order book (price impact)
        if len(snapshot.bids) >= 2 and len(snapshot.asks) >= 2:
            bid_slope = (snapshot.bids[0].price - snapshot.bids[1].price) / max(
                snapshot.bids[1].size, 1
            )
            ask_slope = (snapshot.asks[1].price - snapshot.asks[0].price) / max(
                snapshot.asks[1].size, 1
            )
        else:
            bid_slope = ask_slope = 0.0

        return {
            "spread": spread,
            "spread_pct": spread_pct,
            "mid_price": mid_price,
            "depth_imbalance": depth_imbalance,
            "total_bid_volume": total_bid_volume,
            "total_ask_volume": total_ask_volume,
            "bid_slope": bid_slope,
            "ask_slope": ask_slope,
            "volume_ratio": total_bid_volume / max(total_ask_volume, 1),
        }

    def get_institutional_pressure_score(self, signal: OFISignal) -> Dict:
        """
        Calculate institutional pressure score based on OFI signal

        Args:
            signal: OFI signal to analyze

        Returns:
            Dictionary with pressure metrics
        """
        if not signal:
            return {"pressure_score": 0.0, "confidence": 0.0}

        # Base pressure score from z-score
        pressure_score = abs(signal.ofi_zscore)

        # Confidence based on volume and depth
        volume_confidence = min(
            (signal.bid_volume + signal.ask_volume) / 1000000, 1.0
        )  # Normalize to $1M
        depth_confidence = (
            min(signal.depth_level / 10, 1.0) if signal.depth_level > 0 else 0.5
        )

        # Overall confidence
        confidence = (volume_confidence + depth_confidence) / 2

        # Adjust pressure score by confidence
        adjusted_score = pressure_score * confidence

        return {
            "pressure_score": adjusted_score,
            "raw_zscore": signal.ofi_zscore,
            "confidence": confidence,
            "direction": signal.direction,
            "volume_confidence": volume_confidence,
            "depth_confidence": depth_confidence,
        }

    def reset(self):
        """Reset detector state"""
        self.ofi_history.clear()
        self.imbalance_history.clear()
        self.prev_snapshot = None
        self.rolling_mean = 0.0
        self.rolling_std = 1.0
        logger.info("Order Flow Imbalance detector reset")
