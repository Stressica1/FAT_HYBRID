"""
Alpha Decay Signal Scorer
Implements signal decay and persistence tracking for professional-grade scoring
"""

import time
import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional
from collections import deque
import logging

logger = logging.getLogger(__name__)


@dataclass
class SignalDecay:
    """Tracks signal decay over time"""

    initial_strength: float
    discovery_time: float
    half_life: float  # Time for signal to decay to 50% strength
    current_strength: float


class AlphaDecayScorer:
    """
    Implements alpha decay modeling for institutional signals
    Professional feature: signals lose value over time
    """

    def __init__(self):
        self.signal_history: Dict[str, deque] = {}
        self.active_signals: Dict[str, SignalDecay] = {}

        # Decay parameters (in seconds)
        self.decay_params = {
            "funding_velocity": 1800,  # 30 minutes
            "oi_delta": 900,  # 15 minutes
            "cascade_risk": 300,  # 5 minutes (urgent)
            "flow_persistence": 600,  # 10 minutes
            "iceberg_detection": 120,  # 2 minutes
        }

    def add_signal(self, signal_type: str, strength: float, symbol: str):
        """Add a new signal with decay tracking"""
        key = f"{symbol}_{signal_type}"

        # Create decay entry
        decay = SignalDecay(
            initial_strength=strength,
            discovery_time=time.time(),
            half_life=self.decay_params.get(signal_type, 600),
            current_strength=strength,
        )

        self.active_signals[key] = decay

        # Track history
        if signal_type not in self.signal_history:
            self.signal_history[signal_type] = deque(maxlen=100)
        self.signal_history[signal_type].append(
            {"symbol": symbol, "strength": strength, "time": time.time()}
        )

    def get_current_strength(self, signal_type: str, symbol: str) -> float:
        """Get decayed signal strength"""
        key = f"{symbol}_{signal_type}"

        if key not in self.active_signals:
            return 0.0

        decay = self.active_signals[key]
        elapsed = time.time() - decay.discovery_time

        # Exponential decay: strength = initial * (0.5)^(elapsed/half_life)
        decayed_strength = decay.initial_strength * (0.5 ** (elapsed / decay.half_life))

        # Update current strength
        decay.current_strength = decayed_strength

        # Remove if too weak
        if decayed_strength < 0.01:
            del self.active_signals[key]
            return 0.0

        return decayed_strength

    def calculate_decay_adjusted_score(
        self, symbol: str, raw_signals: Dict[str, float]
    ) -> Dict[str, float]:
        """
        Calculate scores with alpha decay adjustment

        Returns:
            Dict with 'raw_score', 'decay_adjusted_score', 'decay_penalty'
        """
        total_raw = sum(raw_signals.values())
        total_decayed = 0.0
        decay_components = {}

        for signal_type, strength in raw_signals.items():
            decayed = self.get_current_strength(signal_type, symbol)
            total_decayed += decayed
            decay_components[signal_type] = {
                "raw": strength,
                "decayed": decayed,
                "retention_ratio": decayed / max(strength, 0.001),
            }

        decay_penalty = total_raw - total_decayed

        return {
            "raw_score": total_raw,
            "decay_adjusted_score": total_decayed,
            "decay_penalty": decay_penalty,
            "components": decay_components,
            "overall_retention": total_decayed / max(total_raw, 0.001),
        }
