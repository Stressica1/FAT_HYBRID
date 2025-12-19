"""
VPIN Toxicity Detector
======================

Volume Synchronized Probability of Informed Trading implementation
based on Easley, López de Prado, and O'Hara research.

Detects institutional order flow toxicity that precedes major price movements.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
import logging
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class VPINSignal:
    """VPIN signal data structure"""

    vpin_value: float
    vpin_cdf: float
    vpin_zscore: float
    bucket_volume: float
    buy_volume: float
    sell_volume: float
    timestamp: pd.Timestamp
    is_toxic: bool


class VPINToxicityDetector:
    """
    VPIN (Volume Synchronized Probability of Informed Trading) Detector

    Implements volume bucketing approach to measure order flow toxicity.
    High VPIN values indicate informed trading activity (institutional dumping).
    """

    def __init__(
        self,
        bucket_size: float = 1000000.0,  # $1M volume buckets
        window_size: int = 50,  # Number of buckets for CDF calculation
        toxicity_threshold: float = 0.5,  # VPIN z-score threshold for toxicity
        min_trades_per_bucket: int = 10,
    ):
        """
        Initialize VPIN detector

        Args:
            bucket_size: Volume size for each bucket (in quote currency)
            window_size: Number of historical buckets for statistical analysis
            toxicity_threshold: Z-score threshold to flag toxic flow
            min_trades_per_bucket: Minimum trades required for valid bucket
        """
        self.bucket_size = bucket_size
        self.window_size = window_size
        self.toxicity_threshold = toxicity_threshold
        self.min_trades_per_bucket = min_trades_per_bucket

        self.volume_buckets: List[Dict] = []
        self.vpin_history: List[float] = []

    def classify_trade_direction(self, trade_price: float, mid_price: float) -> int:
        """
        Classify trade as buy (1) or sell (-1) based on price relative to mid

        Args:
            trade_price: Execution price of the trade
            mid_price: Mid-price at execution time

        Returns:
            1 for buy trade, -1 for sell trade
        """
        if trade_price > mid_price:
            return 1  # Aggressive buy
        elif trade_price < mid_price:
            return -1  # Aggressive sell
        else:
            # Trade at mid-price - use tick rule
            return 1 if np.random.random() > 0.5 else -1

    def process_trade(
        self,
        trade_price: float,
        trade_size: float,
        mid_price: float,
        timestamp: pd.Timestamp,
    ) -> Optional[VPINSignal]:
        """
        Process single trade and update volume buckets

        Args:
            trade_price: Execution price
            trade_size: Trade size in base currency
            mid_price: Current mid-price
            timestamp: Trade timestamp

        Returns:
            VPIN signal if bucket is complete, None otherwise
        """
        trade_volume = trade_price * trade_size
        direction = self.classify_trade_direction(trade_price, mid_price)

        # Initialize current bucket if needed
        if not self.volume_buckets or self.volume_buckets[-1]["is_complete"]:
            self.volume_buckets.append(
                {
                    "buy_volume": 0.0,
                    "sell_volume": 0.0,
                    "total_volume": 0.0,
                    "trade_count": 0,
                    "is_complete": False,
                    "start_time": timestamp,
                }
            )

        current_bucket = self.volume_buckets[-1]

        # Add trade to current bucket
        if direction == 1:
            current_bucket["buy_volume"] += trade_volume
        else:
            current_bucket["sell_volume"] += trade_volume

        current_bucket["total_volume"] += trade_volume
        current_bucket["trade_count"] += 1

        # Check if bucket is complete
        if current_bucket["total_volume"] >= self.bucket_size:
            if current_bucket["trade_count"] >= self.min_trades_per_bucket:
                current_bucket["is_complete"] = True
                current_bucket["end_time"] = timestamp

                # Calculate VPIN for this bucket
                return self._calculate_vpin(current_bucket)
            else:
                # Not enough trades, discard and start new bucket
                self.volume_buckets.pop()

        return None

    def _calculate_vpin(self, bucket: Dict) -> VPINSignal:
        """
        Calculate VPIN value for completed bucket

        Args:
            bucket: Completed volume bucket data

        Returns:
            VPIN signal with calculated metrics
        """
        buy_volume = bucket["buy_volume"]
        sell_volume = bucket["sell_volume"]
        total_volume = bucket["total_volume"]

        # VPIN calculation: |Buy Volume - Sell Volume| / Total Volume
        vpin_value = abs(buy_volume - sell_volume) / total_volume

        # Add to history
        self.vpin_history.append(vpin_value)

        # Keep only recent history for CDF calculation
        if len(self.vpin_history) > self.window_size:
            self.vpin_history.pop(0)

        # Calculate CDF and z-score
        vpin_cdf = self._calculate_vpin_cdf(vpin_value)
        vpin_zscore = self._calculate_vpin_zscore(vpin_value)

        # Determine if toxic
        is_toxic = vpin_zscore > self.toxicity_threshold

        return VPINSignal(
            vpin_value=vpin_value,
            vpin_cdf=vpin_cdf,
            vpin_zscore=vpin_zscore,
            bucket_volume=total_volume,
            buy_volume=buy_volume,
            sell_volume=sell_volume,
            timestamp=bucket.get("end_time", pd.Timestamp.now()),
            is_toxic=is_toxic,
        )

    def _calculate_vpin_cdf(self, current_vpin: float) -> float:
        """
        Calculate empirical CDF for current VPIN value

        Args:
            current_vpin: Current VPIN value

        Returns:
            CDF value (0-1)
        """
        if len(self.vpin_history) < 2:
            return 0.5

        # Empirical CDF: proportion of values <= current
        values_le_current = sum(1 for v in self.vpin_history if v <= current_vpin)
        return values_le_current / len(self.vpin_history)

    def _calculate_vpin_zscore(self, current_vpin: float) -> float:
        """
        Calculate z-score for current VPIN value

        Args:
            current_vpin: Current VPIN value

        Returns:
            Z-score value
        """
        if len(self.vpin_history) < 3:
            return 0.0

        mean_vpin = np.mean(self.vpin_history)
        std_vpin = np.std(self.vpin_history)

        if std_vpin == 0:
            return 0.0

        return (current_vpin - mean_vpin) / std_vpin

    def get_current_toxicity_level(self) -> Dict:
        """
        Get current market toxicity assessment

        Returns:
            Dictionary with toxicity metrics
        """
        if not self.vpin_history:
            return {
                "current_vpin": 0.0,
                "avg_vpin": 0.0,
                "toxicity_level": "UNKNOWN",
                "is_toxic": False,
                "sample_size": 0,
            }

        current_vpin = self.vpin_history[-1] if self.vpin_history else 0.0
        avg_vpin = np.mean(self.vpin_history)
        current_zscore = self._calculate_vpin_zscore(current_vpin)

        # Determine toxicity level
        if current_zscore > 2.0:
            toxicity_level = "EXTREME"
        elif current_zscore > 1.5:
            toxicity_level = "HIGH"
        elif current_zscore > 1.0:
            toxicity_level = "MODERATE"
        elif current_zscore > 0.5:
            toxicity_level = "LOW"
        else:
            toxicity_level = "NORMAL"

        return {
            "current_vpin": current_vpin,
            "avg_vpin": avg_vpin,
            "current_zscore": current_zscore,
            "toxicity_level": toxicity_level,
            "is_toxic": current_zscore > self.toxicity_threshold,
            "sample_size": len(self.vpin_history),
        }

    def reset(self):
        """Reset detector state"""
        self.volume_buckets.clear()
        self.vpin_history.clear()
        logger.info("VPIN detector reset")
