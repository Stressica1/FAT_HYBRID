"""
Rolling Statistics Normalizer
Implements real-time z-score normalization using Welford's algorithm
"""

import numpy as np
from collections import deque
from typing import Dict, Tuple
import logging

logger = logging.getLogger(__name__)


class RollingNormalizer:
    """
    Maintains rolling mean and standard deviation for signal normalization
    Uses Welford's algorithm for numerical stability
    """

    def __init__(self, window_size: int = 1000):
        self.window_size = window_size
        self.data_windows: Dict[str, deque] = {}
        self.running_stats: Dict[str, Dict] = {}

    def update(self, signal_name: str, value: float) -> Tuple[float, float, float]:
        """
        Update rolling stats and return (value, z_score, percentile)

        Args:
            signal_name: Name of the signal
            value: New value to add

        Returns:
            Tuple of (raw_value, z_score, percentile)
        """
        # Initialize if needed
        if signal_name not in self.data_windows:
            self.data_windows[signal_name] = deque(maxlen=self.window_size)
            self.running_stats[signal_name] = {
                "count": 0,
                "mean": 0.0,
                "m2": 0.0,  # Sum of squares of differences from mean
            }

        window = self.data_windows[signal_name]
        stats = self.running_stats[signal_name]

        # Add new value
        window.append(value)

        # Update running statistics using Welford's algorithm
        stats["count"] += 1
        delta = value - stats["mean"]
        stats["mean"] += delta / stats["count"]
        delta2 = value - stats["mean"]
        stats["m2"] += delta * delta2

        # Calculate z-score if we have enough data
        if stats["count"] > 10:  # Minimum samples for stable calculation
            variance = stats["m2"] / (stats["count"] - 1)
            std_dev = np.sqrt(variance)

            if std_dev > 0:
                z_score = (value - stats["mean"]) / std_dev
            else:
                z_score = 0.0

            # Calculate percentile (simplified)
            sorted_values = sorted(list(window))
            percentile = (
                np.searchsorted(sorted_values, value) / len(sorted_values) * 100
            )

            return value, z_score, percentile
        else:
            return value, 0.0, 50.0

    def get_stats(self, signal_name: str) -> Dict:
        """Get current statistics for a signal"""
        if signal_name not in self.running_stats:
            return {}

        stats = self.running_stats[signal_name]
        if stats["count"] > 1:
            variance = stats["m2"] / (stats["count"] - 1)
            std_dev = np.sqrt(variance)
            return {
                "count": stats["count"],
                "mean": stats["mean"],
                "std_dev": std_dev,
                "variance": variance,
            }
        return {}
